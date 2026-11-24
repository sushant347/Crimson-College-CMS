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
@router.get("", response_model=List[NoticeResponse], summary="Notices addressed to me")
def list_notices(
    all_notices: bool = Query(
        default=False, description="Faculty/Admin: ignore targeting and see every notice"
    ),
    pinned_first: bool = Query(default=True),
    search: Optional[str] = Query(default=None, max_length=100),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Notices the caller is entitled to read, pinned items first.

    ``all_notices=true`` is honoured only for Faculty and Admin; for anyone else
    the flag is ignored rather than rejected, so a crafted request cannot widen
    a student's view.
    """
    stmt = select(Notice).options(selectinload(Notice.author))

    is_privileged = current_user.role in (UserRole.FACULTY, UserRole.ADMIN)
    if not (all_notices and is_privileged):
        stmt = _visible_to(stmt, current_user)

    if search:
        pattern = f"%{search}%"
        stmt = stmt.where(or_(Notice.title.ilike(pattern), Notice.body.ilike(pattern)))

    order = [Notice.created_at.desc()]
    if pinned_first:
        order.insert(0, Notice.is_pinned.desc())

    return db.execute(stmt.order_by(*order).offset(skip).limit(limit)).scalars().all()


@router.get("/{notice_id}", response_model=NoticeResponse, summary="Read one notice")
def get_notice(
    notice_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notice = _get_notice_or_404(db, notice_id)
    if not _can_read(notice, current_user):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This notice is not addressed to you",
        )
    return notice


# ═════════════════════════════════════════════════════════════════════════════
#  WRITE
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "",
    response_model=NoticeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Publish a targeted notice (Faculty / Admin)",
)
def create_notice(
    payload: NoticeCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Publish a notice aimed at a role, a department, both, or everyone.

    A Faculty member may only publish into **their own** department. Leaving
    ``target_dept`` blank as Faculty is interpreted as "my department" rather
     than "campus-wide", because a department head addressing the whole
    institution should be a deliberate Admin action, not an omission.
    """
    target_dept = payload.target_dept

    if current_user.role == UserRole.FACULTY:
        if current_user.department:
            if target_dept is None:
                target_dept = current_user.department
            elif target_dept != current_user.department:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"You may only publish notices for your own department "
                           f"({current_user.department})",
                )

    notice = Notice(
        title=payload.title.strip(),
        body=payload.body.strip(),
        target_role=payload.target_role,
        target_dept=target_dept,
        is_pinned=payload.is_pinned,
        posted_by=current_user.user_id,
    )
    db.add(notice)
    db.flush()

    audience = " / ".join(
        filter(None, [
            notice.target_role.value if notice.target_role else "all roles",
            notice.target_dept or "all departments",
        ])
    )
    write_audit_log(db, current_user, "PUBLISH", "Notice", notice.notice_id,
                    f"{notice.title} -> {audience}", request)
    db.commit()
    db.refresh(notice)
    return notice


@router.put("/{notice_id}", response_model=NoticeResponse,
            summary="Edit a notice (Faculty / Admin)")
def update_notice(
    notice_id: int,
    payload: NoticeUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """A Faculty member may edit only their own notices; an Admin may edit any."""
    notice = _get_notice_or_404(db, notice_id)
    if current_user.role == UserRole.FACULTY and notice.posted_by != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You did not publish this notice",
        )

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")

    if (
        current_user.role == UserRole.FACULTY
        and changes.get("target_dept") not in (None, current_user.department)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You may only target your own department",
        )

    for field, value in changes.items():
        setattr(notice, field, value.strip() if isinstance(value, str) else value)

    write_audit_log(db, current_user, "UPDATE", "Notice", notice_id,
                    ", ".join(sorted(changes)), request)
    db.commit()
    db.refresh(notice)
    return notice


@router.delete("/{notice_id}", response_model=MessageResponse,
               summary="Delete a notice (Faculty / Admin)")
def delete_notice(
    notice_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    notice = _get_notice_or_404(db, notice_id)
    if current_user.role == UserRole.FACULTY and notice.posted_by != current_user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You did not publish this notice",
        )
    write_audit_log(db, current_user, "DELETE", "Notice", notice_id, notice.title, request)
    db.delete(notice)
    db.commit()
    return MessageResponse(detail="Notice deleted")
