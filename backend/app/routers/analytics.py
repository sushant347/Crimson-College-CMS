"""
Analytics and reporting.

Every figure is produced by a SQL aggregate rather than by loading rows into
Python, so the dashboard stays fast as the dataset grows.  The composite
indexes declared in `models.py` (`(subject_id, date)`, `(status, created_at)`,
`(event_id, checked_in)`) are the ones these queries rely on.
"""

from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, Query, HTTPException
from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_admin_or_faculty,
    require_staff,
)
from app.models import (
    Assignment,
    Attendance,
    AttendanceStatus,
    AuditLog,
    Complaint,
    ComplaintStatus,
    Event,
    EventRegistration,
    ItemStatus,
    LostFoundItem,
    Result,
    StudentProfile,
    Subject,
    User,
    UserRole,
)
from app.schemas import (
    AdminDashboard,
    AttendanceTrendPoint,
    AttendanceTrendResponse,
    ComplaintResolutionResponse,
    ComplaintStatusCount,
    CountByLabel,
    EventParticipationResponse,
    EventParticipationRow,
    StudentDashboard,
    SubjectTrendSeries,
    SystemSummary,
    TeacherDashboard,
)

router = APIRouter(prefix="/analytics", tags=["Analytics & Reports"])

# SQL expression: 1 when the row is Present, else 0.
PRESENT_CASE = case((Attendance.status == AttendanceStatus.PRESENT.value, 1), else_=0)


def _percent(part: int | float, whole: int | float) -> float:
    """Safe percentage, rounded to two decimals."""
    return round(part / whole * 100, 2) if whole else 0.0


def _count(db: Session, model, *conditions) -> int:
    stmt = select(func.count()).select_from(model)
    for condition in conditions:
        stmt = stmt.where(condition)
    return int(db.execute(stmt).scalar_one() or 0)


# ═════════════════════════════════════════════════════════════════════════════
