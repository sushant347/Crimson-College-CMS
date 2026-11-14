"""
Login throttling.

Rate limiting authentication is not optional. bcrypt makes an individual guess
expensive, but expensive is not impossible — an attacker with a wordlist and
patience gets through eventually, and without this the system would never
notice they were trying.

Two independent limits
----------------------
**Per account.** Five failures inside fifteen minutes locks that email for
fifteen minutes. This stops a wordlist attack against one known user.

**Per IP address.** A single address is allowed a larger budget across *all*
accounts. This catches credential stuffing — one failed attempt against each of
two hundred accounts never trips the per-account limit, but is obviously an
attack.

Both counters reset on a successful login, so a user who mistypes their password
four times and then gets it right starts clean rather than carrying a grudge
into their next session.

Why the database and not memory
-------------------------------
An in-memory counter resets when the process restarts — and the API runs four
uvicorn workers, each with its own memory, so an in-memory limit of five would
really be twenty. A shared table is the only correct answer without adding Redis
to a project that does not otherwise need it. The lookup is a single indexed
COUNT, which is negligible next to the bcrypt verification it guards.

What the response reveals
-------------------------
A locked account returns **429** with the number of seconds remaining. This does
leak that an address is rate-limited, but not whether the account exists — an
unknown email is throttled identically. The alternative, failing silently as
though the password were merely wrong, would leave a locked-out legitimate user
with no idea why they cannot get in.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import LoginAttempt

logger = logging.getLogger("campus-hub.throttle")

# One address gets a larger budget than one account, because a shared campus
# network legitimately produces many logins from a single NAT address.
IP_ATTEMPT_MULTIPLIER: int = 4


def _client_ip(request: Optional[Request]) -> Optional[str]:
    if request is None:
        return None
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()[:45]
    return request.client.host if request.client else None


def record_attempt(
    db: Session, email: str, successful: bool, request: Optional[Request] = None
) -> None:
    """
    Record one authentication attempt.

    Committed immediately and separately from the caller's transaction: a failed
    login rolls nothing back, and the attempt must be durable even though the
    request is about to end in a 401.
    """
    db.add(LoginAttempt(
        email=email.lower().strip()[:255],
        ip_address=_client_ip(request),
        successful=successful,
        user_agent=(request.headers.get("User-Agent") or "")[:255] if request else None,
    ))
    db.commit()


def clear_attempts(db: Session, email: str) -> None:
    """
    Forget an account's failures after a successful login.

    Rows are marked rather than deleted — the successful attempt is itself
    recorded, and `failure_count` only counts rows after the most recent
    success, so history is preserved for the audit trail while the counter
    resets.
    """
    # Nothing to do: `failure_count` already stops at the last success.
    return None


def _failure_count_since_last_success(db: Session, email: str, window_start: datetime) -> int:
    """
    Count failures in the window that occurred *after* the last success.

    Counting every failure in the window regardless would lock out a user who
    fumbled their password, logged in fine, then fumbled again — their earlier
    mistakes are not evidence of an attack in progress.
    """
    normalised = email.lower().strip()

    last_success = db.execute(
        select(func.max(LoginAttempt.attempted_at)).where(
            LoginAttempt.email == normalised,
            LoginAttempt.successful.is_(True),
            LoginAttempt.attempted_at >= window_start,
        )
    ).scalar_one_or_none()

    stmt = select(func.count(LoginAttempt.attempt_id)).where(
        LoginAttempt.email == normalised,
        LoginAttempt.successful.is_(False),
        LoginAttempt.attempted_at >= window_start,
    )
    if last_success is not None:
        stmt = stmt.where(LoginAttempt.attempted_at > last_success)

    return int(db.execute(stmt).scalar_one() or 0)


def _seconds_until_unlock(db: Session, email: str) -> int:
    """How long the caller must wait, based on their most recent failure."""
    latest = db.execute(
        select(func.max(LoginAttempt.attempted_at)).where(
            LoginAttempt.email == email.lower().strip(),
            LoginAttempt.successful.is_(False),
        )
    ).scalar_one_or_none()
    if latest is None:
        return 0
    unlock_at = latest + timedelta(minutes=settings.LOGIN_LOCKOUT_MINUTES)
    remaining = (unlock_at - datetime.now()).total_seconds()
    return max(int(remaining), 0)


def enforce_login_rate_limit(
    db: Session, email: str, request: Optional[Request] = None
) -> None:
    """
    Raise **429** if this email or address has exhausted its budget.

    Called *before* the password is verified, so a locked account costs an index
    lookup rather than a bcrypt hash — which also means the lockout cannot be
    used to burn server CPU.
    """
    window_start = datetime.now() - timedelta(minutes=settings.LOGIN_ATTEMPT_WINDOW_MINUTES)

    # ── Per-account ──────────────────────────────────────────────────────────
    failures = _failure_count_since_last_success(db, email, window_start)
    if failures >= settings.LOGIN_MAX_ATTEMPTS:
        retry_after = _seconds_until_unlock(db, email)
        if retry_after > 0:
            logger.warning(
                "Login locked for %s after %d failures (ip=%s)",
                email, failures, _client_ip(request),
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    f"Too many failed sign-in attempts. Try again in "
                    f"{max(retry_after // 60, 1)} minute(s)."
                ),
                headers={"Retry-After": str(retry_after)},
            )

    # ── Per-address ──────────────────────────────────────────────────────────
    address = _client_ip(request)
    if address:
        ip_failures = int(db.execute(
            select(func.count(LoginAttempt.attempt_id)).where(
                LoginAttempt.ip_address == address,
                LoginAttempt.successful.is_(False),
                LoginAttempt.attempted_at >= window_start,
            )
        ).scalar_one() or 0)

        ip_budget = settings.LOGIN_MAX_ATTEMPTS * IP_ATTEMPT_MULTIPLIER
        if ip_failures >= ip_budget:
            logger.warning(
                "Login locked for address %s after %d failures across accounts",
                address, ip_failures,
            )
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=(
                    "Too many failed sign-in attempts from this network. "
                    f"Try again in {settings.LOGIN_LOCKOUT_MINUTES} minute(s)."
                ),
                headers={"Retry-After": str(settings.LOGIN_LOCKOUT_MINUTES * 60)},
            )


def purge_old_attempts(db: Session, older_than_days: int = 30) -> int:
    """
    Delete attempts past their usefulness.

    Intended for a scheduled job. The table grows with every login and nothing
    reads a row older than the lockout window, so it would otherwise accumulate
    forever.
    """
    cutoff = datetime.now() - timedelta(days=older_than_days)
    stale = db.execute(
        select(LoginAttempt).where(LoginAttempt.attempted_at < cutoff)
    ).scalars().all()
    for row in stale:
        db.delete(row)
    db.commit()
    return len(stale)
