"""
Digital notice board with role- and department-based targeting.

Targeting model
---------------
A notice carries two optional targets, and **NULL means "everyone"** in each:

===============  ===============  ==========================================
target_role      target_dept      Reaches
===============  ===============  ==========================================
NULL             NULL             every user on the platform
Student          NULL             every student, any department
NULL             BCA              everyone attached to BCA
Student          BCA              BCA students only
===============  ===============  ==========================================

Resolving a reader's department
-------------------------------
Department lives in two places, because students and staff are modelled
differently:

* a **Student**'s department is on ``student_profiles.department``;
* a **Teacher/Faculty**'s department is on ``users.department``.

``_reader_department()`` resolves the right one, so a department-targeted notice
reaches the staff of that department as well as its students. A reader with no
department resolves to ``None`` and therefore sees only notices with
``target_dept IS NULL`` — it fails closed, never leaking another department's
notices to an unscoped account.

All filtering happens inside the SQLAlchemy 2.0 ``select()``, so a notice the
reader is not entitled to is never loaded into the process.
"""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, selectinload

from app.database import get_db
from app.dependencies import get_current_user, require_min_role, write_audit_log
from app.models import Notice, User, UserRole
from app.schemas import MessageResponse, NoticeCreate, NoticeResponse, NoticeUpdate

router = APIRouter(prefix="/notices", tags=["Notices"])

# Publishing is an institutional act, so it is gated at Faculty — a Teacher can
# post assignments for their own class but cannot address the whole campus.
faculty_or_above = require_min_role(UserRole.FACULTY)


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def _reader_department(user: User) -> Optional[str]:
    """
    The department this reader belongs to, whichever table it is stored in.

    Returns ``None`` for an Admin or an unscoped staff account, which by design
    limits them to globally-targeted notices in the *filtered* view. Admins can
    still see everything through ``all_notices=true``.
    """
    if user.role == UserRole.STUDENT:
        return user.student_profile.department if user.student_profile else None
    return user.department


def _visible_to(stmt: Select, user: User) -> Select:
    """
    Apply the targeting rules to a notice query.

    Both clauses are ``OR``-ed against NULL so an untargeted notice always
    matches, and they are ``AND``-ed together so ``(Student, BCA)`` requires the
    reader to satisfy *both* facets.
    """
    stmt = stmt.where(
        or_(Notice.target_role.is_(None), Notice.target_role == user.role)
    )
    department = _reader_department(user)
    if department is None:
        # No department to match on — only global notices are legible.
        return stmt.where(Notice.target_dept.is_(None))
    return stmt.where(
        or_(Notice.target_dept.is_(None), Notice.target_dept == department)
    )


def _get_notice_or_404(db: Session, notice_id: int) -> Notice:
    stmt = (
        select(Notice)
        .options(selectinload(Notice.author))
        .where(Notice.notice_id == notice_id)
    )
    notice = db.execute(stmt).scalar_one_or_none()
    if notice is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Notice {notice_id} does not exist",
        )
    return notice


def _can_read(notice: Notice, user: User) -> bool:
    """Same rule as `_visible_to`, evaluated against a single loaded row."""
    if user.role in (UserRole.FACULTY, UserRole.ADMIN):
        return True
    if notice.target_role is not None and notice.target_role != user.role:
        return False
    if notice.target_dept is not None:
        return notice.target_dept == _reader_department(user)
    return True


# ═════════════════════════════════════════════════════════════════════════════
#  READ
# ═════════════════════════════════════════════════════════════════════════════
