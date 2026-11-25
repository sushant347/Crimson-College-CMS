"""User & student-profile administration (Admin / Faculty)."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import false, func, or_, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_admin,
    require_admin_or_faculty,
    require_staff,
    write_audit_log,
)
from app.models import StudentProfile, User, UserRole
from app.schemas import (
    MessageResponse,
    StudentProfileResponse,
    StudentProfileUpdate,
    UserCreate,
    UserResponse,
    UserUpdate,
    UserWithProfile,
)

router = APIRouter(prefix="/users", tags=["Users"])


def _scope_by_department(stmt, current_user: User, requested_department: Optional[str]):
    """
    Apply department scoping to a ``User``-based query.

    Admin may filter explicitly by ``requested_department`` (or not filter at
    all). Faculty is always confined to their own department regardless of
    what they ask for — the same rule complaints.py/notices.py apply — and a
    Faculty account with no department set fails closed to nothing. The check
    is against ``users.department`` for staff rows and
    ``student_profiles.department`` for student rows, since the two model
    departments differently, so a department filter reaches both a
    department's staff and its students in one query.
    """
    department = requested_department
    if current_user.role == UserRole.FACULTY:
        if not current_user.department:
            return stmt.where(false())
        department = current_user.department

    if not department:
        return stmt

    return stmt.outerjoin(
        StudentProfile, StudentProfile.user_id == User.user_id
    ).where(
        or_(
            User.department == department,
            StudentProfile.department == department,
        )
    )


