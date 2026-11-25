"""
PDF report generation.

Every report is streamed rather than written to disk: nothing is persisted, so
there is no temporary file to clean up, no stale copy to leak, and concurrent
requests cannot collide over a shared filename.

``StreamingResponse`` is used with an explicit ``Content-Disposition:
attachment`` header, which is what makes the browser show a Save dialog instead
of rendering the PDF inline.
"""

from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import case, false, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    require_admin,
    require_admin_or_faculty,
    require_min_role,
)
from app.models import (
    Attendance,
    AttendanceStatus,
    Complaint,
    Event,
    EventRegistration,
    Result,
    StudentProfile,
    Subject,
    User,
    UserRole,
)
from app.routers.analytics import build_system_summary
from app.services.pdf_service import build_report, build_system_summary_pdf

router = APIRouter(prefix="/reports", tags=["Reports"])

staff_or_above = require_min_role(UserRole.TEACHER)

PRESENT_CASE = case((Attendance.status == AttendanceStatus.PRESENT.value, 1), else_=0)


def _pdf_response(payload: bytes, filename: str) -> StreamingResponse:
    """
    Wrap raw PDF bytes in a download response.

    ``BytesIO`` keeps the document in memory: these reports are a few tens of
    kilobytes, so streaming from RAM is both faster and safer than writing a
    temporary file and hoping something deletes it.
    """
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            # Reports are point-in-time snapshots — never let a proxy serve a
            # stale copy of yesterday's figures.
            "Cache-Control": "no-store, must-revalidate",
            # Lets the browser show a progress bar for the download.
            "Content-Length": str(len(payload)),
        },
    )


# ═════════════════════════════════════════════════════════════════════════════
#  SYSTEM SUMMARY  (the administrator's report)
# ═════════════════════════════════════════════════════════════════════════════
@router.get(
    "/system-summary",
    summary="System summary report as a PDF (Admin)",
    response_class=StreamingResponse,
    responses={200: {"content": {"application/pdf": {}}, "description": "PDF document"}},
)
def system_summary_pdf(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin),
):
    """
    Every headline figure for the institution, as a flat printable PDF.

    The numbers come from ``build_system_summary``, the same function that backs
    ``GET /api/analytics/system-summary`` — so the PDF and the dashboard can
    never quote different values for the same metric. Each figure is a SQL
    aggregate; no table is loaded into memory to be counted.
    """
    summary = build_system_summary(db)

    sections: Sequence[Tuple[str, List[Tuple[str, object]]]] = [
        ("User accounts", [
            ("Total users", summary.total_users),
            ("Students", summary.total_students),
            ("Teachers", summary.total_teachers),
            ("Faculty", summary.total_faculty),
            ("Administrators", summary.total_admins),
            ("Active accounts", summary.active_users),
            ("Deactivated accounts", summary.inactive_users),
        ]),
        ("Academics", [
            ("Subjects offered", summary.total_subjects),
            ("Assignments posted", summary.total_assignments),
            ("Attendance records", summary.attendance_records),
            ("Average attendance", f"{summary.average_attendance}%"),
            ("Attendance threshold", f"{settings.ATTENDANCE_THRESHOLD}%"),
            ("Results published", summary.published_results),
            ("Results awaiting approval", summary.pending_results),
        ]),
        ("Complaints", [
            ("Total complaints", summary.total_complaints),
            ("Unresolved", summary.unresolved_complaints),
            ("Resolved", summary.resolved_complaints),
            (
                "Resolution rate",
                f"{round(summary.resolved_complaints / summary.total_complaints * 100, 2)}%"
                if summary.total_complaints else "n/a",
            ),
        ]),
        ("Events", [
            ("Events held", summary.total_events),
            ("Total registrations", summary.total_registrations),
            ("Checked in at the door", summary.total_checked_in),
            (
                "Turnout rate",
                f"{round(summary.total_checked_in / summary.total_registrations * 100, 2)}%"
                if summary.total_registrations else "n/a",
            ),
        ]),
        ("Lost & Found", [
            ("Open listings", summary.lost_found_open),
            ("Items returned", summary.lost_found_returned),
        ]),
    ]

    pdf = build_system_summary_pdf(summary, sections)
    stamp = summary.generated_at.strftime("%Y%m%d-%H%M")
    return _pdf_response(pdf, f"campus-hub-system-summary-{stamp}.pdf")


# ═════════════════════════════════════════════════════════════════════════════
#  OPERATIONAL REPORTS
# ═════════════════════════════════════════════════════════════════════════════
@router.get(
    "/attendance",
    summary="Subject-wise attendance report (Teacher / Faculty / Admin)",
    response_class=StreamingResponse,
)
def attendance_report(
    days: Optional[int] = Query(default=None, ge=1, le=365),
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Classes held, attended and the resulting percentage, per subject.

    Teacher/Faculty are confined to their own department, the same rule
    complaints.py/notices.py apply — otherwise this PDF would hand a
    department head campus-wide figures the live dashboard already hides
    from them. A staff account with no department set fails closed to an
    empty report. Admin is unrestricted.
    """
    stmt = (
        select(
            Subject.code,
            Subject.name,
            func.count(Attendance.attendance_id),
            func.sum(PRESENT_CASE),
        )
        .join(Attendance, Attendance.subject_id == Subject.subject_id)
        .group_by(Subject.subject_id, Subject.code, Subject.name)
        .order_by(Subject.code)
    )
    if days is not None:
        stmt = stmt.where(Attendance.date >= date.today() - timedelta(days=days))
    if current_user.role in (UserRole.TEACHER, UserRole.FACULTY):
        if current_user.department:
            stmt = stmt.where(Subject.department == current_user.department)
        else:
            stmt = stmt.where(false())

    rows = db.execute(stmt).all()
    table = []
    below = 0
    for code, name, held, present in rows:
        held, present = int(held or 0), int(present or 0)
        percentage = round(present / held * 100, 1) if held else 0.0
        if percentage < settings.ATTENDANCE_THRESHOLD:
            below += 1
        table.append((code, name, held, present, f"{percentage}%"))

    pdf = build_report(
        "Attendance Report",
        f"Subject-wise summary{f' — last {days} days' if days else ''}",
        ["Code", "Subject", "Classes held", "Present", "Percentage"],
        table,
        summary_lines=[
            f"Subjects covered: {len(table)}",
            f"Eligibility threshold: {settings.ATTENDANCE_THRESHOLD}%",
            f"Subjects below threshold: {below}",
        ],
    )
    return _pdf_response(pdf, "attendance-report.pdf")


@router.get(
    "/complaints",
    summary="Complaints register report (Teacher / Faculty / Admin)",
    response_class=StreamingResponse,
)
def complaints_report(
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    The complaint register, newest first.

    Teacher/Faculty see complaints assigned to them or filed by their own
    department — the same rule ``complaints.py``'s ``_apply_visibility``
    applies to the live listing, so the PDF can never show a staff member
    more than the screen already does. Admin is unrestricted.
    """
    stmt = (
        select(
            Complaint.complaint_id,
            StudentProfile.roll_no,
            Complaint.category,
            Complaint.title,
            Complaint.status,
            Complaint.created_at,
        )
        .join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
        .order_by(Complaint.created_at.desc())
        .limit(400)
    )
    if current_user.role != UserRole.ADMIN:
        conditions = [Complaint.assigned_to == current_user.user_id]
        if current_user.department:
            conditions.append(StudentProfile.department == current_user.department)
        stmt = stmt.where(or_(*conditions))

    rows = db.execute(stmt).all()

    table = [
        (
            complaint_id,
            roll_no,
            getattr(category, "value", category),
            title[:38],
            getattr(state, "value", state),
            created.strftime("%d %b %Y"),
        )
        for complaint_id, roll_no, category, title, state, created in rows
    ]
    resolved = sum(1 for row in table if row[4] == "Resolved")

    pdf = build_report(
        "Complaints Report",
        "All registered complaints",
        ["ID", "Roll No", "Category", "Title", "Status", "Filed"],
        table,
        summary_lines=[
            f"Total complaints: {len(table)}",
            f"Resolved: {resolved}",
            f"Outstanding: {len(table) - resolved}",
        ],
    )
    return _pdf_response(pdf, "complaints-report.pdf")


@router.get(
    "/events",
    summary="Event participation report (Faculty / Admin)",
    response_class=StreamingResponse,
)
def events_report(
    db: Session = Depends(get_db),
    _: User = Depends(require_admin_or_faculty),
):
    """Registrations against actual check-ins, per event."""
    checked_in_case = case((EventRegistration.checked_in.is_(True), 1), else_=0)
    rows = db.execute(
        select(
            Event.title,
            Event.event_date,
            Event.venue,
            Event.capacity,
            func.count(EventRegistration.reg_id),
            func.sum(checked_in_case),
        )
        .outerjoin(EventRegistration, EventRegistration.event_id == Event.event_id)
        .group_by(Event.event_id, Event.title, Event.event_date, Event.venue, Event.capacity)
        .order_by(Event.event_date.desc())
    ).all()

    table = []
    total_registrations = total_checked_in = 0
    for title, event_date, venue, capacity, registrations, checked_in in rows:
        registrations, checked_in = int(registrations or 0), int(checked_in or 0)
        total_registrations += registrations
        total_checked_in += checked_in
        table.append((
            title[:30],
            event_date.strftime("%d %b %Y"),
            venue[:18],
            capacity,
            registrations,
            checked_in,
            f"{round(checked_in / registrations * 100, 1)}%" if registrations else "—",
        ))

    pdf = build_report(
        "Event Participation Report",
        "Registrations versus door check-ins",
        ["Event", "Date", "Venue", "Cap.", "Registered", "Arrived", "Turnout"],
        table,
        summary_lines=[
            f"Events: {len(table)}",
            f"Total registrations: {total_registrations}",
            f"Total checked in: {total_checked_in}",
            f"Overall turnout: "
            f"{round(total_checked_in / total_registrations * 100, 2) if total_registrations else 0}%",
        ],
    )
    return _pdf_response(pdf, "event-participation-report.pdf")


@router.get(
    "/my-result",
    summary="My academic result as a PDF (Student)",
    response_class=StreamingResponse,
)
def my_result_report(
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
):
    """
    The caller's own published results.

    Unpublished marks are excluded by the query, so a student cannot obtain a
    provisional grade by downloading the PDF instead of reading the screen.
    """
    rows = db.execute(
        select(Subject.code, Subject.name, Result.exam_type, Result.marks, Result.max_marks)
        .join(Result, Result.subject_id == Subject.subject_id)
        .where(Result.student_id == profile.student_id, Result.is_published.is_(True))
        .order_by(Subject.code)
    ).all()

    table = [
        (
            code,
            name[:26],
            getattr(exam, "value", exam),
            marks,
            max_marks,
            f"{round(marks / max_marks * 100, 1)}%" if max_marks else "—",
        )
        for code, name, exam, marks, max_marks in rows
    ]
    average = (
        round(sum(row[3] / row[4] * 100 for row in table) / len(table), 2) if table else 0
    )

    pdf = build_report(
        "Academic Result",
        f"{profile.full_name} · {profile.roll_no}",
        ["Code", "Subject", "Exam", "Marks", "Out of", "Percentage"],
        table,
        summary_lines=[
            f"Semester: {profile.semester}",
            f"Department: {profile.department}",
            f"Entries published: {len(table)}",
            f"Average: {average}%",
        ],
    )
    return _pdf_response(pdf, f"result-{profile.roll_no}.pdf")
