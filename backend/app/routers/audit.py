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


