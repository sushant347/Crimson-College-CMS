"""
Audit trail API.

Mounted under ``/api/admin`` and restricted to Admin. The trail records who did
what, so exposing it widely would itself be a disclosure: a Teacher could read
which student filed which complaint by watching the entity ids go past.

Reads only. There is no endpoint to edit or delete an entry, by design — an
audit log that its subjects can rewrite is not an audit log. Entries age out
through a retention job at the database level, never through the API.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import require_admin
from app.models import AuditLog, User
from app.schemas import AuditLogPage, AuditLogResponse, AuditStats, CountByLabel

router = APIRouter(prefix="/admin", tags=["Audit Trail"])


def _apply_filters(
    stmt: Select,
    user_id: Optional[int],
    action: Optional[str],
    entity: Optional[str],
    method: Optional[str],
    date_from: Optional[date],
    date_to: Optional[date],
    failures_only: bool,
    search: Optional[str],
) -> Select:
    """Shared filter chain, so the page query and its COUNT can never diverge."""
    if user_id is not None:
        stmt = stmt.where(AuditLog.user_id == user_id)
    if action:
        stmt = stmt.where(AuditLog.action == action)
    if entity:
        stmt = stmt.where(AuditLog.entity == entity)
    if method:
        stmt = stmt.where(AuditLog.method == method.upper())
    if date_from is not None:
        stmt = stmt.where(AuditLog.timestamp >= datetime.combine(date_from, datetime.min.time()))
    if date_to is not None:
        stmt = stmt.where(AuditLog.timestamp <= datetime.combine(date_to, datetime.max.time()))
    if failures_only:
        stmt = stmt.where(AuditLog.status_code >= 400)
    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(
            or_(
                AuditLog.action.ilike(pattern),
                AuditLog.entity.ilike(pattern),
                AuditLog.detail.ilike(pattern),
                AuditLog.path.ilike(pattern),
            )
        )
    return stmt


@router.get(
    "/audit-logs",
    response_model=AuditLogPage,
    summary="Paginated audit trail, newest first (Admin)",
)
def list_audit_logs(
    user_id: Optional[int] = Query(default=None, ge=1),
    action: Optional[str] = Query(default=None, max_length=80),
    entity: Optional[str] = Query(default=None, max_length=60),
    method: Optional[str] = Query(default=None, max_length=10),
    date_from: Optional[date] = None,
    date_to: Optional[date] = None,
    failures_only: bool = Query(default=False, description="Only 4xx/5xx outcomes"),
    search: Optional[str] = Query(default=None, max_length=100),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Page through the audit trail, most recent first.

    The total is a separate ``COUNT`` over the same filters rather than
    ``len(items)``, because the page is capped — without it the UI cannot tell
    whether 50 rows means "50 entries" or "the first 50 of 12,000".

    Ordering is ``timestamp DESC, log_id DESC``. The second key matters: entries
    written in the same second would otherwise come back in an unstable order,
    and a row could appear on two consecutive pages while another was skipped.
    """
    base = select(AuditLog)
    filtered = _apply_filters(
        base, user_id, action, entity, method, date_from, date_to, failures_only, search
    )

    total = int(db.execute(
        _apply_filters(
            select(func.count(AuditLog.log_id)), user_id, action, entity, method,
            date_from, date_to, failures_only, search,
        )
    ).scalar_one() or 0)

    items = db.execute(
        filtered
        .options(selectinload(AuditLog.user))
        .order_by(AuditLog.timestamp.desc(), AuditLog.log_id.desc())
        .offset(offset)
        .limit(limit)
    ).scalars().all()

    return AuditLogPage(
        total=total,
        limit=limit,
        offset=offset,
        returned=len(items),
        has_more=offset + len(items) < total,
        items=[AuditLogResponse.model_validate(row) for row in items],
    )


@router.get("/audit-logs/stats", response_model=AuditStats,
            summary="Audit trail summary (Admin)")
def audit_stats(
    days: int = Query(default=7, ge=1, le=90),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """Aggregate counts for the dashboard header, all computed by SQL."""
    now = datetime.now()
    today_start = datetime.combine(now.date(), datetime.min.time())
    window_start = now - timedelta(days=days)

    def count(*conditions) -> int:
        stmt = select(func.count(AuditLog.log_id))
        for condition in conditions:
            stmt = stmt.where(condition)
        return int(db.execute(stmt).scalar_one() or 0)

    by_action = [
        CountByLabel(label=str(row[0]), value=float(row[1]))
        for row in db.execute(
            select(AuditLog.action, func.count(AuditLog.log_id))
            .group_by(AuditLog.action)
            .order_by(func.count(AuditLog.log_id).desc())
            .limit(12)
        ).all()
    ]
    by_entity = [
        CountByLabel(label=str(row[0]), value=float(row[1]))
        for row in db.execute(
            select(AuditLog.entity, func.count(AuditLog.log_id))
            .group_by(AuditLog.entity)
            .order_by(func.count(AuditLog.log_id).desc())
            .limit(12)
        ).all()
    ]

    successes = count(AuditLog.status_code < 400)
    failures = count(AuditLog.status_code >= 400)
    unknown = count(AuditLog.status_code.is_(None))

    return AuditStats(
        total_entries=count(),
        entries_today=count(AuditLog.timestamp >= today_start),
        entries_last_7_days=count(AuditLog.timestamp >= window_start),
        distinct_actors=int(db.execute(
            select(func.count(func.distinct(AuditLog.user_id)))
            .where(AuditLog.user_id.is_not(None))
        ).scalar_one() or 0),
        failed_actions=failures,
        by_action=by_action,
        by_entity=by_entity,
        by_status_class=[
            CountByLabel(label="Succeeded", value=float(successes)),
            CountByLabel(label="Rejected", value=float(failures)),
            CountByLabel(label="Unrecorded", value=float(unknown)),
        ],
    )


@router.get("/audit-logs/actions", response_model=List[str],
            summary="Distinct action names (Admin)")
def list_actions(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    """Populates the filter dropdown from real data rather than a hard-coded list."""
    return [
        str(row) for row in db.execute(
            select(AuditLog.action).distinct().order_by(AuditLog.action)
        ).scalars().all()
    ]


@router.get("/audit-logs/entities", response_model=List[str],
            summary="Distinct entity names (Admin)")
def list_entities(db: Session = Depends(get_db), _: User = Depends(require_admin)):
    return [
        str(row) for row in db.execute(
            select(AuditLog.entity).distinct().order_by(AuditLog.entity)
        ).scalars().all()
    ]


@router.get("/retention", summary="Table growth and retention policy (Admin)")
def retention_status(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Report how large the growing tables are and what the policy would remove.

    Always a dry run — this endpoint reports, it never deletes. Deletion is a
    scheduled job (``scripts/retention.py``), not something reachable over HTTP,
    because a destructive operation should not be one mistaken click away.
    """
    from app.core import retention

    results = retention.run_all(db, dry_run=True)
    return {
        "policy": {
            "audit_logs_days": retention.AUDIT_LOG_DAYS,
            "login_attempts_days": retention.LOGIN_ATTEMPT_DAYS,
            "password_reset_tokens_days": retention.RESET_TOKEN_DAYS,
        },
        "tables": [
            {
                "table": r.table,
                "total_rows": r.total_rows,
                "expired_rows": r.expired_rows,
                "retention_days": r.cutoff_days,
            }
            for r in results.values()
        ],
        "note": "Run scripts/retention.py to apply. This endpoint never deletes.",
    }


@router.get("/audit-logs/{log_id}", response_model=AuditLogResponse,
            summary="One audit entry (Admin)")
def get_audit_log(
    log_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    entry = db.execute(
        select(AuditLog).options(selectinload(AuditLog.user))
        .where(AuditLog.log_id == log_id)
    ).scalar_one_or_none()
    if entry is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audit entry {log_id} does not exist",
        )
    return entry
