"""
Security core — password hashing and JSON Web Token handling.

Nothing in this module touches the database or FastAPI; it is a pure utility
layer so it can be unit-tested in isolation and reused by scripts (e.g. the
seeder).

Password storage
----------------
Passwords are hashed with **bcrypt** via passlib.  bcrypt is deliberately slow
and salts every hash automatically, so identical passwords produce different
digests and offline cracking is expensive.  Plaintext passwords are never
stored, logged, or returned.

Tokens
------
Short-lived stateless access tokens (JWT, HS256) carry the user id in `sub`
plus the role, so the RBAC layer can make a decision without a database round
trip when it only needs the claim.  Every token also carries `exp` (expiry),
`iat` (issued at) and `type` so an access token can never be replayed where a
refresh token is expected.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import settings

# ── Reset-token helpers ──────────────────────────────────────────────────────
def generate_reset_token() -> tuple[str, str]:
    """
    Mint a password-reset permit.

    Returns ``(plaintext, sha256_hex)``. Only the digest is ever stored: a
    database leak must not hand an attacker a working reset link for every
    pending request, and a password reset is a complete account takeover.

    SHA-256 rather than bcrypt here on purpose. bcrypt exists to make *guessing*
    expensive, which matters for a human-chosen password with maybe 40 bits of
    entropy. This token has 256 bits from a CSPRNG — it cannot be guessed, so
    the slow hash buys nothing and would only add latency to every reset
    attempt.
    """
    plaintext = secrets.token_urlsafe(32)
    return plaintext, hash_reset_token(plaintext)


def hash_reset_token(plaintext: str) -> str:
    """Digest a reset token for storage or lookup. Must match `generate_reset_token`."""
    return hashlib.sha256(plaintext.encode("utf-8")).hexdigest()


# ── Password hashing context ─────────────────────────────────────────────────
# `deprecated="auto"` lets passlib transparently re-hash on login if the
# default scheme is ever upgraded.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=12)

# Token type discriminators
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_REFRESH = "refresh"


# ═════════════════════════════════════════════════════════════════════════════
#  PASSWORDS
# ═════════════════════════════════════════════════════════════════════════════
def hash_password(password: str) -> str:
    """Return a salted bcrypt digest of `password`."""
    # bcrypt silently truncates beyond 72 bytes; truncate explicitly so the
    # behaviour is visible rather than surprising.
    return pwd_context.hash(password[:72])


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """
    Constant-time check of a candidate password against a stored digest.

    Returns False (never raises) on a malformed or legacy hash, so a corrupt
    row cannot turn a failed login into a 500.
    """
    try:
        return pwd_context.verify(plain_password[:72], hashed_password)
    except ValueError:
        return False


# ═════════════════════════════════════════════════════════════════════════════
#  JSON WEB TOKENS
# ═════════════════════════════════════════════════════════════════════════════
def _create_token(
    subject: str | int,
    token_type: str,
    expires_delta: timedelta,
    extra_claims: Optional[Dict[str, Any]] = None,
) -> str:
    """Internal helper — encode a signed JWT with standard registered claims."""
    # Deliberately UTC-aware, unlike the rest of the system: RFC 7519 defines
    # `iat` and `exp` as UNIX epoch seconds, which are UTC by definition. A
    # naive local datetime here would encode the wrong epoch and tokens would
    # expire at the wrong moment. Token claims are the one place the shared
    # application clock is the wrong tool.
    now = datetime.now(timezone.utc)
    payload: Dict[str, Any] = {
        "sub": str(subject),          # RFC 7519 requires `sub` to be a string
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
        # A unique token id. Without it, two tokens minted for the same subject
        # within the same second have identical payloads and therefore identical
        # signatures — which would make refresh-token *rotation* a no-op, handing
        # back the very token it was supposed to replace.
        "jti": secrets.token_urlsafe(12),
    }
    if extra_claims:
        payload.update(extra_claims)

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_access_token(
    subject: str | int,
    role: Optional[str] = None,
    token_version: int = 0,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Issue a short-lived access token.

    Args:
        subject: the user's primary key.
        role:    the user's role, embedded as a convenience claim.
        token_version: the account's current version, checked on every request
                       so a revoked session stops working immediately.
        expires_delta: overrides ACCESS_TOKEN_EXPIRE_MINUTES when supplied.
    """
    delta = expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    claims: Dict[str, Any] = {"tv": token_version}
    if role:
        claims["role"] = role
    return _create_token(subject, TOKEN_TYPE_ACCESS, delta, extra_claims=claims)


def create_refresh_token(
    subject: str | int,
    token_version: int = 0,
    expires_delta: Optional[timedelta] = None,
) -> str:
    """
    Issue a long-lived refresh token, used only to mint new access tokens.

    Carries the same ``tv`` claim as the access token. A JWT cannot be
    un-issued — that is the price of statelessness — so this counter is the
    kill switch: bumping it on the account invalidates every token minted
    before, without any server-side session store.
    """
    delta = expires_delta or timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    return _create_token(
        subject, TOKEN_TYPE_REFRESH, delta, extra_claims={"tv": token_version}
    )


def token_version_of(payload: Dict[str, Any]) -> int:
    """
    Read the version claim, defaulting to 0.

    Tokens issued before this feature existed have no ``tv`` claim; treating a
    missing claim as 0 means they remain valid until their own expiry rather
    than logging out every user the moment the feature ships.
    """
    try:
        return int(payload.get("tv", 0))
    except (TypeError, ValueError):
        return 0


def decode_token(token: str, expected_type: str = TOKEN_TYPE_ACCESS) -> Optional[Dict[str, Any]]:
    """
    Verify and decode a JWT.

    Returns the claims dict, or ``None`` if the signature is invalid, the token
    has expired, or its `type` claim does not match `expected_type`.
    Callers translate ``None`` into a 401 — the reason is intentionally not
    disclosed to the client.
    """
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
    except JWTError:
        return None

    if payload.get("type") != expected_type:
        return None
    if payload.get("sub") is None:
        return None

    return payload


def get_subject_from_token(token: str) -> Optional[int]:
    """Convenience helper returning the user id encoded in an access token."""
    payload = decode_token(token)
    if not payload:
        return None
    try:
        return int(payload["sub"])
    except (KeyError, TypeError, ValueError):
        return None
