"""
Authentication router — registration, login, and identity.

Endpoints
---------
POST /auth/register     create an account (and StudentProfile when role=Student)
POST /auth/login        exchange credentials for a JWT access token
POST /auth/login/token  same, in OAuth2 form-encoded shape (for Swagger's
                        Authorize button)
GET  /auth/me           the authenticated user, with profile when applicable
PUT  /auth/password     change own password
"""

from datetime import timedelta

import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.clock import now as clock_now
from app.core.email import notify_password_changed, notify_password_reset
from app.core.security import (
    TOKEN_TYPE_REFRESH,
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_reset_token,
    hash_password,
    hash_reset_token,
    token_version_of,
    verify_password,
)
from app.core.throttle import enforce_login_rate_limit, record_attempt
from app.database import get_db
from app.dependencies import get_current_user, write_audit_log
from app.models import PasswordResetToken, StudentProfile, User, UserRole
from app.schemas import (
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    PasswordChange,
    RefreshRequest,
    ResetPasswordRequest,
    Token,
    UserRegisterRequest,
    UserResponse,
    UserWithProfile,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new account",
)
def register(payload: UserRegisterRequest, request: Request, db: Session = Depends(get_db)):
    """
    Create a Student account with a bcrypt-hashed password.

    Every account created through this public endpoint is a Student — the
    payload has no ``role`` field to accept, so there is nothing for a client
    to escalate. Staff and Admin accounts are provisioned separately by an
    administrator via ``POST /users``.

    When profile fields are supplied, the User and the StudentProfile are
    written in the same transaction so a student can never end up with an
    account but no academic record.
    """
    email = payload.email.lower().strip()

    if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )

    user = User(
        email=email,
        password_hash=hash_password(payload.password),  # plaintext is never stored
        role=UserRole.STUDENT,
        full_name=payload.full_name,
        is_active=True,
    )
    db.add(user)
    db.flush()  # populates user.user_id without committing

    if payload.roll_no and payload.full_name:
        duplicate = db.execute(
            select(StudentProfile).where(StudentProfile.roll_no == payload.roll_no)
        ).scalar_one_or_none()
        if duplicate:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This roll number is already registered",
            )
        db.add(
            StudentProfile(
                user_id=user.user_id,
                roll_no=payload.roll_no,
                full_name=payload.full_name,
                semester=payload.semester or 1,
                department=payload.department or "General",
                phone=payload.phone,
            )
        )

    write_audit_log(db, user, "REGISTER", "User", user.user_id,
                    "role=Student", request)
    db.commit()
    db.refresh(user)
    return user


# ═════════════════════════════════════════════════════════════════════════════
def _issue_token(db: Session, email: str, password: str, request: Request) -> tuple[Token, str, str]:
    """
    Verify credentials and mint a token pair.

    Order matters: the rate limit is checked **before** the password is hashed,
    so a locked account costs one indexed lookup rather than a full bcrypt
    verification. That keeps a lockout from being usable as a way to burn CPU.
    """
    normalised = email.lower().strip()

    # Raises 429 when this account or address has exhausted its budget.
    enforce_login_rate_limit(db, normalised, request)

    user = db.execute(
        select(User).where(User.email == normalised)
    ).scalar_one_or_none()

    # One generic message for both "no such user" and "wrong password" so the
    # endpoint cannot be used to enumerate registered email addresses. The
    # failure is still recorded, so an attack on a non-existent account is
    # throttled exactly like an attack on a real one.
    if user is None or not verify_password(password, user.password_hash):
        record_attempt(db, normalised, successful=False, request=request)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not user.is_active:
        # Counted as a failure: a deactivated account is a plausible target, and
        # an attacker should not get unlimited probes at one just because the
        # password happens to be right.
        record_attempt(db, normalised, successful=False, request=request)
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Contact the administrator.",
        )

    # Success resets the counter: `failure_count` only counts failures after the
    # most recent success, so a user who fumbles then succeeds starts clean.
    record_attempt(db, normalised, successful=True, request=request)

    access = create_access_token(
        subject=user.user_id, role=user.role.value, token_version=user.token_version
    )
    refresh = create_refresh_token(
        subject=user.user_id, token_version=user.token_version
    )

    write_audit_log(db, user, "LOGIN", "User", user.user_id, None, request)
    db.commit()

    public_token = Token(
        access_token=access if settings.AUTH_EXPOSE_TOKENS else None,
        refresh_token=refresh if settings.AUTH_EXPOSE_TOKENS else None,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        role=user.role,
    )
    return public_token, access, refresh


def _set_auth_cookies(response: Response, token: Token, access: str, refresh: str) -> None:
    """Issue browser-session cookies without exposing JWTs to JavaScript."""
    secure = settings.AUTH_COOKIE_SECURE and settings.is_production
    response.set_cookie("csh_access", access, httponly=True, secure=secure,
                        samesite=settings.AUTH_COOKIE_SAMESITE,
                        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
                        path="/")
    response.set_cookie("csh_refresh", refresh, httponly=True, secure=secure,
                        samesite=settings.AUTH_COOKIE_SAMESITE,
                        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
                        path="/api/auth")
    response.set_cookie(settings.CSRF_COOKIE_NAME, secrets.token_urlsafe(32),
                        httponly=False, secure=secure,
                        samesite=settings.AUTH_COOKIE_SAMESITE,
                        max_age=settings.REFRESH_TOKEN_EXPIRE_DAYS * 86400,
                        path="/")


@router.post("/login", response_model=Token, summary="Log in")
def login(payload: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Verify credentials and return a signed access token."""
    token, access, refresh = _issue_token(db, payload.email, payload.password, request)
    _set_auth_cookies(response, token, access, refresh)
    return token


@router.post("/login/token", response_model=Token, include_in_schema=False)
def login_oauth_form(
    request: Request,
    response: Response,
    form: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    """OAuth2 form-encoded variant so Swagger UI's Authorize button works."""
    token, access, refresh = _issue_token(db, form.username, form.password, request)
    _set_auth_cookies(response, token, access, refresh)
    return token


@router.post("/refresh", response_model=Token, summary="Exchange a refresh token")
def refresh_access_token(
    payload: RefreshRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    """
    Mint a fresh access token from a refresh token.

    Why the split exists: the access token is short-lived so a stolen one stops
    working quickly, but expiring a user's session every hour mid-task is
    hostile. The refresh token is long-lived and used *only* here, so it is sent
    once an hour rather than on every request — far less exposure than simply
    making the access token last a week.

    Three checks, all of which must pass:

    * the token's signature is valid and it has not expired;
    * its ``type`` claim is ``refresh`` — an access token cannot be replayed
      here to extend itself indefinitely;
    * the account still exists and is still active, so deactivating a user
      revokes their session at the next refresh rather than a week later.

    A new refresh token is issued alongside (rotation), so a captured refresh
    token has a bounded useful life even if the theft goes unnoticed.
    """
    refresh_token = payload.refresh_token or request.cookies.get("csh_refresh")
    claims = decode_token(refresh_token, expected_type=TOKEN_TYPE_REFRESH) if refresh_token else None
    if claims is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired refresh token. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        user_id = int(claims["sub"])
    except (KeyError, TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed refresh token. Please sign in again.",
        )

    user = db.execute(select(User).where(User.user_id == user_id)).scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account no longer exists.",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated.",
        )

    # The revocation check. A refresh token minted before the account's version
    # was bumped is refused here, which is what makes "change your password"
    # actually end a thief's session rather than merely start a second one.
    if token_version_of(claims) != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This session has been revoked. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access = create_access_token(
        subject=user.user_id, role=user.role.value, token_version=user.token_version
    )
    refresh = create_refresh_token(
        subject=user.user_id, token_version=user.token_version
    )
    token = Token(
        access_token=access if settings.AUTH_EXPOSE_TOKENS else None,
        refresh_token=refresh if settings.AUTH_EXPOSE_TOKENS else None,
        token_type="bearer",
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        refresh_expires_in=settings.REFRESH_TOKEN_EXPIRE_DAYS * 24 * 3600,
        role=user.role,
    )
    _set_auth_cookies(response, token, access, refresh)
    return token


# ═════════════════════════════════════════════════════════════════════════════
@router.get("/me", response_model=UserWithProfile, summary="Current user")
def read_me(current_user: User = Depends(get_current_user)):
    """Return the authenticated user, including the student profile if present."""
    return current_user


@router.post("/logout", response_model=MessageResponse, summary="Sign out")
def logout(response: Response):
    """Clear browser auth cookies without changing other sessions."""
    response.delete_cookie("csh_access", path="/")
    response.delete_cookie("csh_refresh", path="/api/auth")
    response.delete_cookie(settings.CSRF_COOKIE_NAME, path="/")
    return MessageResponse(detail="Signed out")


# ═════════════════════════════════════════════════════════════════════════════
#  PASSWORD RESET
# ═════════════════════════════════════════════════════════════════════════════
# How long a reset link works. Short enough that a link left in an unattended
# mailbox goes stale quickly; long enough that someone can finish reading their
# email and act on it.
RESET_TOKEN_MINUTES = 30

# A single account may hold this many unspent links at once. Beyond it, the
# oldest are invalidated — otherwise repeatedly pressing "forgot password"
# would accumulate a growing set of simultaneously valid ways into the account.
MAX_ACTIVE_RESET_TOKENS = 3


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
    summary="Request a password reset link",
)
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Send a reset link, if the account exists.

    **The response is identical either way.** Returning "no such account" would
    turn this endpoint into an email-address oracle: an attacker could confirm
    which addresses are registered simply by asking. So an unknown address is
    accepted silently, and nothing is sent.

    Throttled through the same counter as login, so this cannot be used to
    flood a mailbox or to enumerate addresses by timing the response.

    The token is generated here, hashed, and only the digest is stored. The
    plaintext leaves this function exactly once, inside the email.
    """
    normalised = payload.email.lower().strip()

    # Same budget as login: this endpoint sends mail and touches an account, so
    # it deserves the same protection.
    enforce_login_rate_limit(db, normalised, request)

    user = db.execute(select(User).where(User.email == normalised)).scalar_one_or_none()

    # Deliberately identical wording whether or not the account exists.
    generic = MessageResponse(
        detail="If an account exists for that address, a reset link has been sent. "
               "Check your inbox, including the spam folder."
    )

    if user is None or not user.is_active:
        # Record the attempt so repeated probing is throttled like a failed login.
        record_attempt(db, normalised, successful=False, request=request)
        return generic

    # Retire the oldest outstanding links beyond the cap.
    active = db.execute(
        select(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
            PasswordResetToken.expires_at > clock_now(),
        )
        .order_by(PasswordResetToken.created_at.desc())
    ).scalars().all()
    for stale in active[MAX_ACTIVE_RESET_TOKENS - 1:]:
        stale.used_at = clock_now()

    plaintext, digest = generate_reset_token()
    db.add(PasswordResetToken(
        user_id=user.user_id,
        token_hash=digest,
        expires_at=clock_now() + timedelta(minutes=RESET_TOKEN_MINUTES),
        requested_ip=(request.client.host if request.client else None),
    ))

    # The audit entry records that a reset was requested — never the token.
    write_audit_log(db, user, "PASSWORD_RESET_REQUESTED", "User",
                    user.user_id, None, request)
    db.commit()

    # The frontend route that redeems it. Built from the configured origin so a
    # link in an email points at the deployment that sent it.
    origin = settings.cors_origin_list[0] if settings.cors_origin_list else ""
    background.add_task(
        notify_password_reset,
        user.email,
        f"{origin}/reset-password?token={plaintext}",
        RESET_TOKEN_MINUTES,
    )
    return generic


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    summary="Redeem a reset link and set a new password",
)
def reset_password(
    payload: ResetPasswordRequest,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
):
    """
    Set a new password using a reset permit.

    The token is looked up **by digest** — the plaintext is hashed and compared,
    never stored, so this works without the server ever having held it.

    Four things happen on success, and all four matter:

    1. The password is replaced.
    2. This permit is marked used, so the link cannot be replayed.
    3. **Every other permit for the account is invalidated**, so a second link
       sitting in the mailbox from an earlier request is now dead.
    4. ``token_version`` is bumped, signing out every existing session — because
       if this reset was prompted by a compromise, the attacker's session must
       end here.
    """
    digest = hash_reset_token(payload.token.strip())

    permit = db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == digest)
    ).scalar_one_or_none()

    # One message for every failure mode — expired, used, or never existed.
    # Distinguishing them would tell an attacker whether a guessed token was
    # ever real.
    invalid = HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="This reset link is invalid or has expired. Please request a new one.",
    )

    if permit is None or permit.is_spent:
        raise invalid

    user = db.get(User, permit.user_id)
    if user is None or not user.is_active:
        raise invalid

    if verify_password(payload.new_password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The new password must be different from your current one",
        )

    user.password_hash = hash_password(payload.new_password)
    user.token_version += 1          # every existing session ends here
    permit.used_at = clock_now()

    # Invalidate any other outstanding link for this account.
    for other in db.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.user_id,
            PasswordResetToken.used_at.is_(None),
        )
    ).scalars().all():
        other.used_at = clock_now()

    write_audit_log(db, user, "PASSWORD_RESET_COMPLETED", "User",
                    user.user_id, "all sessions revoked", request)
    db.commit()

    background.add_task(
        notify_password_changed, user.email,
        clock_now().strftime("%d %b %Y at %H:%M"),
    )
    return MessageResponse(
        detail="Your password has been reset. You can now sign in with it."
    )


@router.post(
    "/logout-everywhere",
    response_model=MessageResponse,
    summary="Sign out of every device",
)
def logout_everywhere(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Invalidate every token issued for this account, including the caller's own.

    The one thing a user can do themselves when they suspect a session has been
    stolen but do not want to change their password. Bumping the version is
    enough — no token store to clear, no per-device bookkeeping.
    """
    current_user.token_version += 1
    write_audit_log(db, current_user, "LOGOUT_EVERYWHERE", "User",
                    current_user.user_id, None, request)
    db.commit()
    return MessageResponse(
        detail="Signed out of every device. Please sign in again."
    )


@router.put("/password", response_model=MessageResponse, summary="Change own password")
def change_password(
    payload: PasswordChange,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect",
        )
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The new password must be different from the current one",
        )

    current_user.password_hash = hash_password(payload.new_password)
    # Every other device is signed out. A password change is what a user does
    # when they suspect compromise; leaving the attacker's session alive would
    # defeat the entire point of the action.
    current_user.token_version += 1

    write_audit_log(db, current_user, "PASSWORD_CHANGE", "User",
                    current_user.user_id, "sessions revoked", request)
    db.commit()

    background.add_task(
        notify_password_changed, current_user.email,
        clock_now().strftime("%d %b %Y at %H:%M"),
    )
    return MessageResponse(
        detail="Password updated. All other signed-in devices have been signed out."
    )
