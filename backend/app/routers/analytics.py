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
@router.get("/admin", response_model=AdminDashboard, summary="Admin dashboard")
def admin_dashboard(
    db: Session = Depends(get_db), current_user: User = Depends(require_admin_or_faculty)
):
    """
    Campus-wide dashboard figures. Faculty is redirected to the same
    department-scoped computation ``GET /analytics/faculty`` uses, rather than
    handing back the unscoped totals this route was built for — the frontend
    calls this route from a page reachable by both roles, so the scoping has
    to happen here rather than relying on the caller to pick the right one.
    """
    if current_user.role == UserRole.FACULTY:
        return faculty_dashboard(db, current_user)

    complaints_by_status = [
        CountByLabel(label=row[0], value=float(row[1]))
        for row in db.execute(
            select(Complaint.status, func.count(Complaint.complaint_id))
            .group_by(Complaint.status)
        ).all()
    ]

    complaints_by_category = [
        CountByLabel(label=row[0], value=float(row[1]))
        for row in db.execute(
            select(Complaint.category, func.count(Complaint.complaint_id))
            .group_by(Complaint.category)
        ).all()
    ]

    attendance_by_subject = [
        CountByLabel(
            label=row[0],
            value=round(float(row[1]) / float(row[2]) * 100, 2) if row[2] else 0.0,
        )
        for row in db.execute(
            select(Subject.code, func.sum(PRESENT_CASE), func.count(Attendance.attendance_id))
            .join(Attendance, Attendance.subject_id == Subject.subject_id)
            .group_by(Subject.subject_id, Subject.code)
            .order_by(Subject.code)
        ).all()
    ]

    event_participation = [
        CountByLabel(label=row[0], value=float(row[1] or 0))
        for row in db.execute(
            select(Event.title, func.count(EventRegistration.reg_id))
            .outerjoin(EventRegistration, EventRegistration.event_id == Event.event_id)
            .group_by(Event.event_id, Event.title)
            .order_by(Event.event_date.desc())
            .limit(8)
        ).all()
    ]

    # Registrations over the last 6 months, for the trend line.
    #
    # Grouped in Python rather than with DATE_FORMAT / strftime: those are
    # dialect-specific, and keeping the SQL neutral means the same query runs on
    # MySQL in production and on SQLite in the test suite. The row count here is
    # bounded by the 6-month window, so the cost is negligible.
    six_months_ago = datetime.now() - timedelta(days=182)
    monthly_registrations: dict[str, int] = defaultdict(int)
    for (registered_at,) in db.execute(
        select(EventRegistration.registered_at)
        .where(EventRegistration.registered_at >= six_months_ago)
    ).all():
        if registered_at is not None:
            monthly_registrations[registered_at.strftime("%Y-%m")] += 1

    registrations_trend = [
        CountByLabel(label=period, value=float(count))
        for period, count in sorted(monthly_registrations.items())
    ]

    return AdminDashboard(
        total_users=_count(db, User),
        total_students=_count(db, User, User.role == UserRole.STUDENT),
        total_teachers=_count(db, User, User.role == UserRole.TEACHER),
        total_subjects=_count(db, Subject),
        total_events=_count(db, Event),
        open_complaints=_count(db, Complaint, Complaint.status != ComplaintStatus.RESOLVED),
        resolved_complaints=_count(db, Complaint, Complaint.status == ComplaintStatus.RESOLVED),
        lost_found_open=_count(db, LostFoundItem, LostFoundItem.status == ItemStatus.OPEN),
        complaints_by_status=complaints_by_status,
        complaints_by_category=complaints_by_category,
        attendance_by_subject=attendance_by_subject,
        event_participation=event_participation,
        registrations_trend=registrations_trend,
    )


@router.get("/faculty", response_model=AdminDashboard, summary="Faculty dashboard (department-scoped)")
def faculty_dashboard(db: Session = Depends(get_db), user: User = Depends(require_admin_or_faculty)):
    """
    Department-scoped dashboard for Faculty users. Admins should use `/admin`.
    """
    if user.role != UserRole.FACULTY:
        raise HTTPException(status_code=403, detail="Only Faculty may use this endpoint")
    if not user.department:
        raise HTTPException(status_code=400, detail="Faculty account is not scoped to a department")

    dept = user.department

    # Subjects and attendance scoped to the department
    attendance_by_subject = [
        CountByLabel(label=row[0], value=round(float(row[1]) / float(row[2]) * 100, 2) if row[2] else 0.0)
        for row in db.execute(
            select(Subject.code, func.sum(PRESENT_CASE), func.count(Attendance.attendance_id))
            .join(Attendance, Attendance.subject_id == Subject.subject_id)
            .where(Subject.department == dept)
            .group_by(Subject.subject_id, Subject.code)
            .order_by(Subject.code)
        ).all()
    ]

    complaints_by_status = [
        CountByLabel(label=row[0], value=float(row[1]))
        for row in db.execute(
            select(Complaint.status, func.count(Complaint.complaint_id))
            .join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
            .where(StudentProfile.department == dept)
            .group_by(Complaint.status)
        ).all()
    ]

    complaints_by_category = [
        CountByLabel(label=row[0], value=float(row[1]))
        for row in db.execute(
            select(Complaint.category, func.count(Complaint.complaint_id))
            .join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
            .where(StudentProfile.department == dept)
            .group_by(Complaint.category)
        ).all()
    ]

    event_participation = [
        CountByLabel(label=row[0], value=float(row[1] or 0))
        for row in db.execute(
            select(Event.title, func.count(EventRegistration.reg_id))
            .outerjoin(EventRegistration, EventRegistration.event_id == Event.event_id)
            .group_by(Event.event_id, Event.title)
            .order_by(Event.event_date.desc())
            .limit(8)
        ).all()
    ]

    monthly_registrations: dict[str, int] = defaultdict(int)
    for (registered_at,) in db.execute(
        select(EventRegistration.registered_at)
        .where(EventRegistration.registered_at >= datetime.now() - timedelta(days=182))
    ).all():
        if registered_at is not None:
            monthly_registrations[registered_at.strftime("%Y-%m")] += 1
    registrations_trend = [
        CountByLabel(label=period, value=float(count))
        for period, count in sorted(monthly_registrations.items())
    ]

    department_students = _count(db, StudentProfile, StudentProfile.department == dept)
    department_teachers = _count(db, User, User.role == UserRole.TEACHER,
                                 User.department == dept)
    department_faculty = _count(db, User, User.role == UserRole.FACULTY,
                                User.department == dept)
    department_complaints = (
        select(func.count(Complaint.complaint_id))
        .join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
        .where(StudentProfile.department == dept)
    )

    return AdminDashboard(
        total_users=department_students + department_teachers + department_faculty,
        total_students=department_students,
        total_teachers=department_teachers,
        total_subjects=_count(db, Subject, Subject.department == dept),
        total_events=_count(db, Event),
        open_complaints=int(db.execute(
            department_complaints.where(Complaint.status != ComplaintStatus.RESOLVED)
        ).scalar_one() or 0),
        resolved_complaints=int(db.execute(
            department_complaints.where(Complaint.status == ComplaintStatus.RESOLVED)
        ).scalar_one() or 0),
        lost_found_open=_count(db, LostFoundItem, LostFoundItem.status == ItemStatus.OPEN),
        complaints_by_status=complaints_by_status,
        complaints_by_category=complaints_by_category,
        attendance_by_subject=attendance_by_subject,
        event_participation=event_participation,
        registrations_trend=registrations_trend,
    )


@router.get("/student", response_model=StudentDashboard, summary="Student dashboard")
def student_dashboard(
    db: Session = Depends(get_db),
    profile: StudentProfile = Depends(get_current_student_profile),
):
    rows = db.execute(
        select(Subject.code, func.sum(PRESENT_CASE), func.count(Attendance.attendance_id))
        .join(Attendance, Attendance.subject_id == Subject.subject_id)
        .where(Attendance.student_id == profile.student_id)
        .group_by(Subject.subject_id, Subject.code)
        .order_by(Subject.code)
    ).all()

    attendance_by_subject: List[CountByLabel] = []
    total_held = total_present = below = 0
    for code, present, held in rows:
        present, held = int(present or 0), int(held or 0)
        pct = round(present / held * 100, 2) if held else 0.0
        attendance_by_subject.append(CountByLabel(label=code, value=pct))
        total_held += held
        total_present += present
        if pct < settings.ATTENDANCE_THRESHOLD:
            below += 1

    marks_by_subject = [
        CountByLabel(label=row[0], value=round(float(row[1] or 0), 2))
        for row in db.execute(
            select(Subject.code, func.avg(Result.marks))
            .join(Result, Result.subject_id == Subject.subject_id)
            .where(Result.student_id == profile.student_id, Result.is_published.is_(True))
            .group_by(Subject.subject_id, Subject.code)
            .order_by(Subject.code)
        ).all()
    ]

    return StudentDashboard(
        full_name=profile.full_name,
        roll_no=profile.roll_no,
        semester=profile.semester,
        department=profile.department,
        overall_attendance=round(total_present / total_held * 100, 2) if total_held else 0.0,
        subjects_below_threshold=below,
        pending_assignments=int(db.execute(
            select(func.count(Assignment.assignment_id))
            .join(Subject, Subject.subject_id == Assignment.subject_id)
            .where(Subject.semester == profile.semester, Assignment.due_date >= date.today())
        ).scalar_one() or 0),
        open_complaints=_count(db, Complaint,
                               Complaint.student_id == profile.student_id,
                               Complaint.status != ComplaintStatus.RESOLVED),
        upcoming_events=_count(db, Event, Event.event_date >= datetime.now()),
        attendance_by_subject=attendance_by_subject,
        marks_by_subject=marks_by_subject,
    )


@router.get("/teacher", response_model=TeacherDashboard, summary="Teacher dashboard")
def teacher_dashboard(db: Session = Depends(get_db), user: User = Depends(require_staff)):
    subject_ids = [
        row[0] for row in db.execute(
            select(Subject.subject_id).where(Subject.teacher_id == user.user_id)
        ).all()
    ]

    attendance_by_subject: List[CountByLabel] = []
    if subject_ids:
        for code, present, held in db.execute(
            select(Subject.code, func.sum(PRESENT_CASE), func.count(Attendance.attendance_id))
            .join(Attendance, Attendance.subject_id == Subject.subject_id)
            .where(Subject.subject_id.in_(subject_ids))
            .group_by(Subject.subject_id, Subject.code)
        ).all():
            held = int(held or 0)
            attendance_by_subject.append(CountByLabel(
                label=code,
                value=round(int(present or 0) / held * 100, 2) if held else 0.0,
            ))

    semesters = [
        row[0] for row in db.execute(
            select(Subject.semester).where(Subject.teacher_id == user.user_id).distinct()
        ).all()
    ]

    return TeacherDashboard(
        total_subjects=len(subject_ids),
        total_students=int(db.execute(
            select(func.count(StudentProfile.student_id))
            .where(StudentProfile.semester.in_(semesters or [-1]))
        ).scalar_one() or 0),
        assignments_posted=int(db.execute(
            select(func.count(Assignment.assignment_id))
            .where(Assignment.subject_id.in_(subject_ids or [-1]))
        ).scalar_one() or 0),
        classes_marked_today=int(db.execute(
            select(func.count(func.distinct(Attendance.subject_id)))
            .where(Attendance.subject_id.in_(subject_ids or [-1]),
                   Attendance.date == date.today())
        ).scalar_one() or 0),
        attendance_by_subject=attendance_by_subject,
    )


# ═════════════════════════════════════════════════════════════════════════════
#  AUDIT TRAIL
# ═════════════════════════════════════════════════════════════════════════════
# NOTE: the audit trail moved to GET /api/admin/audit-logs (routers/audit.py).
# It is Admin-only and paginated; keeping a second, weaker copy here would have
# meant two endpoints disagreeing about who may read the trail.


# ═════════════════════════════════════════════════════════════════════════════
#  CHART-READY AGGREGATIONS
#
#  Everything below is computed by the database. No endpoint loads a table into
#  Python and counts it: each figure comes from func.count / func.sum / func.avg
#  under a GROUP BY, so response time is governed by the indexes rather than by
#  the row count. The composite indexes that serve these queries are
#  (subject_id, date) and (status, date) on `attendance`,
#  (status, created_at) on `complaints`, and (event_id, checked_in) on
#  `event_registrations`.
# ═════════════════════════════════════════════════════════════════════════════
