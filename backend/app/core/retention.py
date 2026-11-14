"""
Data retention.

Three tables grow with every use and are never read once they are old:

* ``audit_logs`` — one row per mutating request, forever
* ``login_attempts`` — one row per sign-in attempt
* ``password_reset_tokens`` — one row per reset request

Left alone they grow without bound. On a campus system that is slow-motion, but
it is still a defect: the audit table is the largest in the schema within a
year, and the indexes that make it fast to query are the same indexes that make
it expensive to write to.

Retention windows are not arbitrary. Each is the shortest period after which the
data genuinely has no reader:

======================  ========  =========================================
Table                   Default   Reasoning
======================  ========  =========================================
audit_logs              365 days  An academic year. An investigation into
                                  last semester's marks must still find the
                                  approval that published them.
login_attempts           30 days  Nothing reads a row older than the 15-minute
                                  lockout window; a month is generous slack
                                  for investigating a suspicious pattern.
password_reset_tokens    90 days  Spent permits are kept only so the audit
                                  trail can show a reset happened.
======================  ========  =========================================

Everything here is **idempotent** and supports a dry run, because a job that
deletes data should be observable before it is trusted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Dict

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.clock import now as clock_now
from app.models import AuditLog, LoginAttempt, PasswordResetToken

logger = logging.getLogger("campus-hub.retention")

# Defaults, overridable per call so a deployment can keep more or less.
AUDIT_LOG_DAYS = 365
LOGIN_ATTEMPT_DAYS = 30
RESET_TOKEN_DAYS = 90


@dataclass
class RetentionResult:
    """What one sweep did, or would do."""

    table: str
    cutoff_days: int
    total_rows: int
    expired_rows: int
    deleted_rows: int
    dry_run: bool

    @property
    def summary(self) -> str:
        verb = "would delete" if self.dry_run else "deleted"
        return (
            f"{self.table}: {self.total_rows} rows, {self.expired_rows} older than "
            f"{self.cutoff_days} days, {verb} {self.deleted_rows}"
        )


def _sweep(db: Session, model, timestamp_column, days: int, dry_run: bool) -> RetentionResult:
    """
    Delete rows older than ``days``.

    Uses a bulk ``DELETE ... WHERE`` rather than loading rows and deleting them
    one by one: the whole point is that there may be a great many, and the ORM
    would materialise every one of them to issue the same statement.
    """
    cutoff = clock_now() - timedelta(days=days)
    table = model.__tablename__

    total = int(db.execute(select(func.count()).select_from(model)).scalar_one() or 0)
    expired = int(db.execute(
        select(func.count()).select_from(model).where(timestamp_column < cutoff)
    ).scalar_one() or 0)

    deleted = 0
    if expired and not dry_run:
        result = db.execute(delete(model).where(timestamp_column < cutoff))
        deleted = result.rowcount or 0
        db.commit()
        logger.info("Retention: removed %d rows from %s older than %d days",
                    deleted, table, days)

    return RetentionResult(
        table=table, cutoff_days=days, total_rows=total,
        expired_rows=expired, deleted_rows=deleted, dry_run=dry_run,
    )


def purge_audit_logs(db: Session, days: int = AUDIT_LOG_DAYS,
                     dry_run: bool = False) -> RetentionResult:
    """Remove audit entries past the retention window."""
    return _sweep(db, AuditLog, AuditLog.timestamp, days, dry_run)


def purge_login_attempts(db: Session, days: int = LOGIN_ATTEMPT_DAYS,
                         dry_run: bool = False) -> RetentionResult:
    """Remove sign-in attempts past the retention window."""
    return _sweep(db, LoginAttempt, LoginAttempt.attempted_at, days, dry_run)


def purge_reset_tokens(db: Session, days: int = RESET_TOKEN_DAYS,
                       dry_run: bool = False) -> RetentionResult:
    """
    Remove old reset permits.

    Note this deletes by **age**, not by spent-ness: an unused permit older than
    the window is long expired anyway, and keeping it would only preserve a
    dead row.
    """
    return _sweep(db, PasswordResetToken, PasswordResetToken.created_at, days, dry_run)


def run_all(
    db: Session,
    dry_run: bool = False,
    audit_days: int = AUDIT_LOG_DAYS,
    attempt_days: int = LOGIN_ATTEMPT_DAYS,
    token_days: int = RESET_TOKEN_DAYS,
) -> Dict[str, RetentionResult]:
    """Sweep every table with a retention policy."""
    return {
        "audit_logs": purge_audit_logs(db, audit_days, dry_run),
        "login_attempts": purge_login_attempts(db, attempt_days, dry_run),
        "password_reset_tokens": purge_reset_tokens(db, token_days, dry_run),
    }
