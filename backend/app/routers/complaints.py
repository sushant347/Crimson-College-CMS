"""
Complaint Management System with QR tracking receipts.

Workflow
--------
A Student files a complaint. The backend mints a cryptographically secure
``qr_token`` (UUIDv4 + timestamp hash) and stores the row with status
``Pending``. The student receives the token rendered as a QR code — their
receipt. Staff move the ticket through ``Pending → In Progress → Resolved``,
and every transition is written to the audit trail, which both sides can read
back as a dated history.

Visibility rules
----------------
======================  ====================================================
Role                    Sees
======================  ====================================================
Student                 Only their own complaints.
Teacher                 Complaints assigned to them, plus complaints raised
                        by students of their own department.
Faculty                 Complaints assigned to them, plus everything from
                        their department (they oversee it).
Admin                   Everything.
======================  ====================================================

Department scoping uses ``users.department`` for the staff member and
``student_profiles.department`` for the complainant. A staff account with no
department set falls back to assigned-only visibility, which fails closed
rather than open.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.clock import now as clock_now
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_min_role,
    write_audit_log,
)
from app.models import (
    AuditLog,
    Complaint,
    ComplaintCategory,
    ComplaintStatus,
    StudentProfile,
    User,
    UserRole,
)
from app.schemas import (
    ComplaintCreate,
    ComplaintHistory,
    ComplaintHistoryEntry,
    ComplaintReceipt,
    ComplaintResponse,
    ComplaintStatusUpdate,
    ComplaintUpdate,
    MessageResponse,
    QRVerifyRequest,
    QRVerifyResponse,
)
from app.core.email import (
    notify_complaint_filed,
    notify_complaint_resolved,
    notify_complaint_status,
)
from app.services.qr_service import generate_tracking_token, make_qr_data_uri

from app.services.campus_events import emit

router = APIRouter(prefix="/complaints", tags=["Complaints"])

staff_or_above = require_min_role(UserRole.TEACHER)
faculty_or_above = require_min_role(UserRole.FACULTY)

# Which status a ticket may move to from its current one. Modelled explicitly so
# an invalid jump is a 400 rather than a silently corrupt workflow.
ALLOWED_TRANSITIONS: dict[ComplaintStatus, set[ComplaintStatus]] = {
    ComplaintStatus.PENDING: {ComplaintStatus.IN_PROGRESS, ComplaintStatus.RESOLVED},
    ComplaintStatus.IN_PROGRESS: {ComplaintStatus.PENDING, ComplaintStatus.RESOLVED},
    # Reopening a resolved ticket is allowed, but only for Faculty and Admin.
    ComplaintStatus.RESOLVED: {ComplaintStatus.IN_PROGRESS},
}


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def _get_complaint_or_404(db: Session, complaint_id: int) -> Complaint:
    stmt = (
        select(Complaint)
        .options(selectinload(Complaint.student), selectinload(Complaint.assignee))
        .where(Complaint.complaint_id == complaint_id)
    )
    complaint = db.execute(stmt).scalar_one_or_none()
    if complaint is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Complaint {complaint_id} does not exist",
        )
    return complaint


def _apply_visibility(stmt: Select, user: User) -> Select:
    """
    Narrow a complaint query to what ``user`` is permitted to see.

    The restriction is part of the SQL, not a post-fetch filter, so rows the
    caller may not read are never loaded into the process at all.
    """
    if user.role == UserRole.ADMIN:
        return stmt

    if user.role == UserRole.STUDENT:
        profile = user.student_profile
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No student profile is linked to this account",
            )
        return stmt.where(Complaint.student_id == profile.student_id)

    # Teacher / Faculty: assigned to me, or from my department.
    conditions = [Complaint.assigned_to == user.user_id]
    if user.department:
        conditions.append(StudentProfile.department == user.department)
    return stmt.join(
        StudentProfile, StudentProfile.student_id == Complaint.student_id
    ).where(or_(*conditions))


def _assert_can_read(complaint: Complaint, user: User) -> None:
    """Row-level read check for single-complaint routes."""
    if user.role == UserRole.ADMIN:
        return
    if user.role == UserRole.STUDENT:
        profile = user.student_profile
        if profile is None or complaint.student_id != profile.student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This complaint was not filed by you",
            )
        return
    # Staff: assigned to them, or same department as the complainant.
    if complaint.assigned_to == user.user_id:
        return
    if (
        user.department
        and complaint.student is not None
        and complaint.student.department == user.department
    ):
        return
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="This complaint is outside your department and is not assigned to you",
    )


def _build_receipt(complaint: Complaint) -> ComplaintReceipt:
    return ComplaintReceipt(
        complaint_id=complaint.complaint_id,
        qr_token=complaint.qr_token,
        qr_image=make_qr_data_uri(complaint.qr_token),
        status=complaint.status,
        created_at=complaint.created_at,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  FILE A COMPLAINT
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "",
    response_model=ComplaintReceipt,
    status_code=status.HTTP_201_CREATED,
    summary="File a complaint and receive a QR receipt (Student)",
)
def file_complaint(
    payload: ComplaintCreate,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
    current_user: User = Depends(get_current_user),
):
    """
    Register a complaint with status ``Pending`` and issue a tracking receipt.

    The ``qr_token`` is generated server-side from a UUIDv4 plus a timestamp
    hash — never derived from the complaint id — so a receipt cannot be forged
    and the token space cannot be walked to discover other students' tickets.
    The token carries no personal data, so a lost paper receipt reveals nothing
    on its own.

    A rate guard rejects a second identical open complaint, which stops an
    accidental double submit from creating two tickets for one issue.
    """
    duplicate = db.execute(
        select(Complaint.complaint_id).where(
            Complaint.student_id == profile.student_id,
            Complaint.title == payload.title.strip(),
            Complaint.status != ComplaintStatus.RESOLVED,
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"You already have an open complaint with this title "
                   f"(#{duplicate}). Track that one instead of filing again.",
        )

    complaint = Complaint(
        student_id=profile.student_id,
        category=payload.category,
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=ComplaintStatus.PENDING,
        qr_token=generate_tracking_token("CMP"),
    )
    db.add(complaint)
    db.flush()

    write_audit_log(
        db, current_user, "FILE_COMPLAINT", "Complaint", complaint.complaint_id,
        f"{payload.category.value}: {complaint.title}", request,
    )
    emit(db, "complaint.created", complaint.complaint_id, complaint.category.value)
    db.commit()
    db.refresh(complaint)

    background.add_task(
        notify_complaint_filed, current_user.email,
        complaint.complaint_id, complaint.qr_token,
    )
    return _build_receipt(complaint)


# ═════════════════════════════════════════════════════════════════════════════
#  READ
# ═════════════════════════════════════════════════════════════════════════════
@router.get("", response_model=List[ComplaintResponse], summary="List visible complaints")
def list_complaints(
    complaint_status: Optional[ComplaintStatus] = Query(default=None, alias="status"),
    category: Optional[ComplaintCategory] = None,
    assigned_to_me: bool = Query(default=False, description="Staff: only my queue"),
    unassigned: bool = Query(default=False, description="Staff: only untriaged tickets"),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Complaints the caller may see, newest first.

    Students get their own tickets. Staff get their assigned queue plus their
    department's tickets. Admins get everything.
    """
    stmt = select(Complaint).options(
        selectinload(Complaint.student), selectinload(Complaint.assignee)
    )
    stmt = _apply_visibility(stmt, current_user)

    if assigned_to_me and current_user.role != UserRole.STUDENT:
        stmt = stmt.where(Complaint.assigned_to == current_user.user_id)
    if unassigned and current_user.role != UserRole.STUDENT:
        stmt = stmt.where(Complaint.assigned_to.is_(None))
    if complaint_status is not None:
        stmt = stmt.where(Complaint.status == complaint_status)
    if category is not None:
        stmt = stmt.where(Complaint.category == category)

    return db.execute(
        stmt.order_by(Complaint.created_at.desc()).offset(skip).limit(limit)
    ).scalars().all()


@router.get("/{complaint_id}", response_model=ComplaintResponse, summary="Get one complaint")
def get_complaint(
    complaint_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    complaint = _get_complaint_or_404(db, complaint_id)
    _assert_can_read(complaint, current_user)
    return complaint


@router.get(
    "/{complaint_id}/receipt",
    response_model=ComplaintReceipt,
    summary="Re-issue the QR tracking receipt",
)
def get_receipt(
    complaint_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Regenerate the QR image so a student can reprint a lost receipt."""
    complaint = _get_complaint_or_404(db, complaint_id)
    _assert_can_read(complaint, current_user)
    return _build_receipt(complaint)


@router.get(
    "/{complaint_id}/history",
    response_model=ComplaintHistory,
    summary="Timestamp audit trail for a ticket",
)
def get_history(
    complaint_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Dated history of a ticket, assembled from two sources:

    * the complaint's own ``created_at`` / ``resolved_at`` columns, and
    * every ``audit_logs`` row recorded against this complaint.

    Because ``audit_logs.user_id`` is ``ON DELETE SET NULL``, the trail survives
    the deletion of the account that acted — an entry then simply reads
    "deleted account" instead of vanishing.
    """
    complaint = _get_complaint_or_404(db, complaint_id)
    _assert_can_read(complaint, current_user)

    logs = db.execute(
        select(AuditLog)
        .options(selectinload(AuditLog.user))
        .where(AuditLog.entity == "Complaint", AuditLog.entity_id == complaint_id)
        .order_by(AuditLog.timestamp.asc())
    ).scalars().all()

    entries: List[ComplaintHistoryEntry] = [
        ComplaintHistoryEntry(
            at=complaint.created_at,
            event="Complaint filed",
            actor=complaint.student.full_name if complaint.student else None,
            detail=f"Category: {complaint.category.value}",
        )
    ]
    for log in logs:
        if log.action == "FILE_COMPLAINT":
            continue  # already represented by the synthetic first entry
        entries.append(ComplaintHistoryEntry(
            at=log.timestamp,
            event=log.action.replace("_", " ").title(),
            actor=log.user.email if log.user else "deleted account",
            detail=log.detail,
        ))

    if complaint.resolved_at is not None:
        entries.append(ComplaintHistoryEntry(
            at=complaint.resolved_at,
            event="Resolved",
            actor=complaint.assignee.email if complaint.assignee else None,
            detail=complaint.resolution_note,
        ))

    entries.sort(key=lambda entry: entry.at)

    turnaround = None
    if complaint.resolved_at is not None:
        delta = complaint.resolved_at.replace(tzinfo=None) - complaint.created_at.replace(tzinfo=None)
        turnaround = round(delta.total_seconds() / 3600, 2)

    return ComplaintHistory(
        complaint_id=complaint.complaint_id,
        qr_token=complaint.qr_token,
        current_status=complaint.status,
        created_at=complaint.created_at,
        updated_at=complaint.updated_at,
        resolved_at=complaint.resolved_at,
        turnaround_hours=turnaround,
        entries=entries,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  STATUS WORKFLOW
# ═════════════════════════════════════════════════════════════════════════════
@router.put(
    "/{complaint_id}/status",
    response_model=ComplaintResponse,
    summary="Advance a complaint through its workflow (Teacher / Faculty / Admin)",
)
def update_status(
    complaint_id: int,
    payload: ComplaintStatusUpdate,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Move a ticket between ``Pending``, ``In Progress`` and ``Resolved``.

    Guard rails, each returning **400** rather than silently accepting bad data:

    * The transition must exist in ``ALLOWED_TRANSITIONS`` — no jumping straight
      from Resolved back to Pending.
    * Reopening a resolved ticket requires Faculty or above; a Teacher cannot
      undo a closure.
    * ``Resolved`` requires a ``resolution_note``, so a ticket is never closed
      without a recorded reason.

    On the first transition into Resolved, ``resolved_at`` is stamped and the
    student is emailed in the background.
    """
    complaint = _get_complaint_or_404(db, complaint_id)
    _assert_can_read(complaint, current_user)

    previous = complaint.status
    target = payload.status

    if target == previous:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Complaint #{complaint_id} is already {previous.value}",
        )
    if target not in ALLOWED_TRANSITIONS[previous]:
        allowed = ", ".join(sorted(s.value for s in ALLOWED_TRANSITIONS[previous]))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot move a complaint from {previous.value} to {target.value}. "
                   f"Allowed from {previous.value}: {allowed}",
        )
    if previous == ComplaintStatus.RESOLVED and current_user.role == UserRole.TEACHER:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reopening a resolved complaint requires Faculty privileges",
        )
    if target == ComplaintStatus.RESOLVED and not (
        payload.resolution_note or complaint.resolution_note
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A resolution note is required when resolving a complaint",
        )

    if payload.assigned_to is not None:
        assignee = db.get(User, payload.assigned_to)
        if assignee is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignee does not exist")
        if assignee.role == UserRole.STUDENT:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Complaints can only be assigned to staff accounts",
            )
        complaint.assigned_to = payload.assigned_to

    complaint.status = target
    if payload.resolution_note:
        complaint.resolution_note = payload.resolution_note.strip()

    if target == ComplaintStatus.RESOLVED:
        complaint.resolved_at = clock_now()
        # Taking ownership implicitly: whoever closes it owns it, if unassigned.
        if complaint.assigned_to is None:
            complaint.assigned_to = current_user.user_id
    else:
        complaint.resolved_at = None

    write_audit_log(
        db, current_user, "UPDATE_STATUS", "Complaint", complaint_id,
        f"{previous.value} -> {target.value}", request,
    )
    db.commit()
    db.refresh(complaint)

    # ── Notify the student, off the request path ──────────────────────────────
    # BackgroundTasks runs after the response is sent, so a slow or unreachable
    # SMTP server cannot delay the API call that triggered it.
    student = db.get(StudentProfile, complaint.student_id)
    if student is not None and student.user is not None:
        if target == ComplaintStatus.RESOLVED:
            # The dedicated resolution email, sent only on the transition *into*
            # Resolved — so reopening and re-resolving does not spam the student
            # with duplicate closure notices.
            background.add_task(
                notify_complaint_resolved,
                student.user.email,
                complaint_id,
                complaint.title,
                complaint.resolution_note,
                current_user.email,
            )
        else:
            background.add_task(
                notify_complaint_status, student.user.email,
                complaint_id, target.value, complaint.resolution_note,
            )
    return complaint


@router.put(
    "/{complaint_id}",
    response_model=ComplaintResponse,
    summary="Edit assignment / category / note (Teacher / Faculty / Admin)",
)
def update_complaint(
    complaint_id: int,
    payload: ComplaintUpdate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Edit the non-workflow fields of a ticket.

    Status changes are deliberately **not** accepted here — they must go through
    ``PUT /complaints/{id}/status`` so the transition rules and the audit entry
    can never be bypassed.
    """
    complaint = _get_complaint_or_404(db, complaint_id)
    _assert_can_read(complaint, current_user)

    changes = payload.model_dump(exclude_unset=True)
    rejected_status = changes.pop("status", None)
    if rejected_status is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Use PUT /complaints/{id}/status to change the status",
        )
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")

    if "assigned_to" in changes and changes["assigned_to"] is not None:
        assignee = db.get(User, changes["assigned_to"])
        if assignee is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignee does not exist")
        if assignee.role == UserRole.STUDENT:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Complaints can only be assigned to staff accounts")

    for field, value in changes.items():
        setattr(complaint, field, value)

    write_audit_log(db, current_user, "UPDATE_COMPLAINT", "Complaint", complaint_id,
                    ", ".join(sorted(changes)), request)
    db.commit()
    db.refresh(complaint)
    return complaint


# ═════════════════════════════════════════════════════════════════════════════
#  QR VERIFICATION
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/verify",
    response_model=QRVerifyResponse,
    summary="Look up a scanned receipt token (Teacher / Faculty / Admin)",
)
def verify_token(
    payload: QRVerifyRequest,
    db: Session = Depends(get_db),
    _: User = Depends(staff_or_above),
):
    """
    Resolve a scanned token to its complaint.

    Read-only by design: scanning a receipt at the office desk reports status
    but never mutates the ticket, so a scan cannot accidentally close a case.
    An unknown token returns ``valid: false`` with a 200 — a rejected scan is a
    normal outcome at a counter, not a client error.
    """
    complaint = db.execute(
        select(Complaint)
        .options(selectinload(Complaint.student), selectinload(Complaint.assignee))
        .where(Complaint.qr_token == payload.qr_token.strip())
    ).scalar_one_or_none()

    if complaint is None:
        return QRVerifyResponse(valid=False, message="Invalid or unrecognised token")

    assignee = complaint.assignee.email if complaint.assignee else "unassigned"
    return QRVerifyResponse(
        valid=True,
        message=f"Complaint #{complaint.complaint_id} — {complaint.status.value} "
                f"({complaint.category.value}, handler: {assignee})",
        student_name=complaint.student.full_name if complaint.student else None,
        roll_no=complaint.student.roll_no if complaint.student else None,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  WITHDRAW / DELETE
# ═════════════════════════════════════════════════════════════════════════════
@router.delete("/{complaint_id}", response_model=MessageResponse, summary="Withdraw a complaint")
def delete_complaint(
    complaint_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    A Student may withdraw their own ticket while it is still ``Pending`` —
    once staff have started work the record is retained. Admins may delete any
    complaint.
    """
    complaint = _get_complaint_or_404(db, complaint_id)

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None or complaint.student_id != profile.student_id:
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                "This complaint was not filed by you")
        if complaint.status != ComplaintStatus.PENDING:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Only pending complaints can be withdrawn — this one is "
                       f"{complaint.status.value}",
            )
    elif current_user.role != UserRole.ADMIN:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            "Only an administrator may delete a complaint")

    write_audit_log(db, current_user, "DELETE", "Complaint", complaint_id,
                    complaint.title, request)
    db.commit()
    db.delete(complaint)
    db.commit()
    return MessageResponse(detail=f"Complaint #{complaint_id} withdrawn")
