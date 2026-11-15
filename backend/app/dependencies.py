"""
Reusable FastAPI dependencies — authentication and Role-Based Access Control.

The RBAC model follows Sandhu et al.: permissions attach to *roles*, users
acquire permissions only by holding a role, and the four roles form a level
hierarchy (Student 1 < Teacher 2 < Faculty 3 < Admin 4) so most access checks
collapse to a single integer comparison.

Two styles of guard are provided:

    RoleChecker(["Admin", "Faculty"])   -> explicit allow-list
    require_min_role(UserRole.TEACHER)  -> hierarchical "this level or above"
"""

from typing import Callable, List, Optional, Sequence

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import decode_token, token_version_of
from app.database import get_db
from app.models import ROLE_LEVEL, StudentProfile, User, UserRole

# tokenUrl is what Swagger UI's "Authorize" button posts to.
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login/token", auto_error=False)

CREDENTIALS_EXCEPTION = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="Could not validate credentials",
    headers={"WWW-Authenticate": "Bearer"},
)


# ═════════════════════════════════════════════════════════════════════════════
#  AUTHENTICATION
# ═════════════════════════════════════════════════════════════════════════════
def get_current_user(
    request: Request,
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    Resolve the bearer token into a live, active `User` row.

    The database is consulted on every request rather than trusting the JWT
    claims alone, so an account that is deactivated or deleted loses access
    immediately instead of when its token happens to expire.
    """
    # Browser sessions use an HttpOnly access cookie. Bearer headers remain
    # supported for Swagger and service-to-service clients.
    token = token or request.cookies.get("csh_access")
    if not token:
        raise CREDENTIALS_EXCEPTION

    payload = decode_token(token)
    if payload is None:
        raise CREDENTIALS_EXCEPTION

    try:
        user_id = int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        raise CREDENTIALS_EXCEPTION

    user = db.execute(select(User).where(User.user_id == user_id)).scalar_one_or_none()
    if user is None:
        raise CREDENTIALS_EXCEPTION
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated",
        )

    # A JWT cannot be un-issued, so revocation is a version check. Anything
    # minted before the account's counter was bumped — by a password change, a
    # reset, or an explicit "sign out everywhere" — is refused here, on every
    # request, not merely at refresh time.
    if token_version_of(payload) != user.token_version:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This session has been revoked. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


def get_current_active_user(current_user: User = Depends(get_current_user)) -> User:
    """Alias kept for readability at call sites that want the intent spelled out."""
    return current_user


# ═════════════════════════════════════════════════════════════════════════════
#  ROLE-BASED ACCESS CONTROL
# ═════════════════════════════════════════════════════════════════════════════
class RoleChecker:
    """
    Dependency class enforcing an explicit allow-list of roles.

    Example:
        admin_or_faculty = RoleChecker(["Admin", "Faculty"])

        @router.get("/reports", dependencies=[Depends(admin_or_faculty)])
        def reports(): ...

    Raises 403 Forbidden when the authenticated user's role is not allowed.
    """

    def __init__(self, allowed_roles: Sequence[str | UserRole]):
        self.allowed_roles: List[UserRole] = [
            role if isinstance(role, UserRole) else UserRole(role) for role in allowed_roles
        ]

    def __call__(self, current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Insufficient permissions. Required role: "
                    + ", ".join(r.value for r in self.allowed_roles)
                ),
            )
        return current_user


def require_min_role(minimum: UserRole) -> Callable[..., User]:
    """
    Factory producing a dependency that enforces the *hierarchical* rule
    "this role or any higher one".

    Example:
        @router.post("/subjects", dependencies=[Depends(require_min_role(UserRole.FACULTY))])
    """

    def checker(current_user: User = Depends(get_current_user)) -> User:
        if ROLE_LEVEL[current_user.role] < ROLE_LEVEL[minimum]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires {minimum.value} privileges or higher",
            )
        return current_user

    return checker


# ── Ready-made guards used across the routers ────────────────────────────────
# Only guards that routes actually use are defined. Exclusive single-role guards
# (Student-only, Teacher-only) are deliberately absent: every such route is
# better expressed with require_min_role, which lets a Faculty member or Admin
# stand in — an Admin who cannot open a page they administer is a bug, not
# security.
require_admin = RoleChecker([UserRole.ADMIN])
require_staff = RoleChecker([UserRole.TEACHER, UserRole.FACULTY, UserRole.ADMIN])
require_admin_or_faculty = RoleChecker([UserRole.FACULTY, UserRole.ADMIN])


# ═════════════════════════════════════════════════════════════════════════════
#  DOMAIN HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def get_current_student_profile(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudentProfile:
    """Return the StudentProfile of the caller, or 404 if they have none."""
    profile = db.execute(
        select(StudentProfile).where(StudentProfile.user_id == current_user.user_id)
    ).scalar_one_or_none()
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No student profile is linked to this account",
        )
    return profile


# ``write_audit_log`` now lives in ``app.core.audit`` alongside the global
# interceptor, so the explicit and automatic paths share one implementation and
# one notion of what an entry looks like. Re-exported here because every router
# already imports it from this module.
from app.core.audit import write_audit_log  # noqa: E402,F401  (re-export)
