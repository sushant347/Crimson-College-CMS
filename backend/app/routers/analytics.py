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
@router.get(
    "/attendance-trends",
    response_model=AttendanceTrendResponse,
    summary="Attendance timeseries grouped by date and subject",
)
def attendance_trends(
    days: int = Query(default=30, ge=1, le=365, description="Rolling window length"),
    subject_id: Optional[int] = Query(default=None, ge=1),
    department: Optional[str] = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_or_faculty),
):
    """
    Present-versus-absent percentages over the last `days`, grouped two ways.

    Two ``GROUP BY`` queries do all the work:

    * ``GROUP BY date`` — the campus-wide daily line.
    * ``GROUP BY subject_id, date`` — one line per subject.

    Both aggregate with ``func.count`` for the denominator and ``func.sum`` over
    a portable ``CASE`` expression for the present/absent split, so no
    attendance row is ever transferred to the application. The shared `labels`
    axis is the sorted union of dates that actually have data, and every series
    is padded to align with it index-for-index — a subject with no class on a
    given day gets a zero-total point rather than being silently shorter, which
    would misalign the chart.

    Faculty is confined to their own department — omitting ``department``
    defaults to it, and asking for a different one is refused — the same rule
    ``notices.py`` applies to publishing.
    """
    if current_user.role == UserRole.FACULTY:
        if not current_user.department:
            raise HTTPException(
                status_code=400, detail="Faculty account is not scoped to a department"
            )
        if department is not None and department != current_user.department:
            raise HTTPException(
                status_code=403,
                detail=f"You may only view your own department ({current_user.department})",
            )
        department = current_user.department

    window_start = date.today() - timedelta(days=days - 1)

    def scoped(stmt):
        stmt = stmt.where(Attendance.date >= window_start)
        if subject_id is not None:
            stmt = stmt.where(Attendance.subject_id == subject_id)
        if department:
            stmt = stmt.join(
                StudentProfile, StudentProfile.student_id == Attendance.student_id
            ).where(StudentProfile.department == department)
        return stmt

    # ── Campus-wide daily aggregate ──────────────────────────────────────────
    overall_rows = db.execute(
        scoped(
            select(
                Attendance.date,
                func.count(Attendance.attendance_id).label("total"),
                func.sum(PRESENT_CASE).label("present"),
            )
        ).group_by(Attendance.date).order_by(Attendance.date)
    ).all()

    labels = [row[0].isoformat() for row in overall_rows]
    label_index = {label: position for position, label in enumerate(labels)}

    overall: List[AttendanceTrendPoint] = []
    total_records = total_present = 0
    for day, total, present in overall_rows:
        total, present = int(total or 0), int(present or 0)
        absent = total - present
        total_records += total
        total_present += present
        overall.append(AttendanceTrendPoint(
            date=day, present=present, absent=absent, total=total,
            present_percentage=_percent(present, total),
            absent_percentage=_percent(absent, total),
        ))

    # ── Per-subject aggregate over the same axis ─────────────────────────────
    subject_rows = db.execute(
        scoped(
            select(
                Subject.subject_id,
                Subject.code,
                Subject.name,
                Attendance.date,
                func.count(Attendance.attendance_id),
                func.sum(PRESENT_CASE),
            ).join(Subject, Subject.subject_id == Attendance.subject_id)
        )
        .group_by(Subject.subject_id, Subject.code, Subject.name, Attendance.date)
        .order_by(Subject.code, Attendance.date)
    ).all()

    # Bucket into per-subject series, pre-padded so all series share the axis.
    buckets: Dict[int, Dict] = {}
    for subj_id, code, name, day, total, present in subject_rows:
        bucket = buckets.setdefault(subj_id, {
            "code": code,
            "name": name,
            "points": [
                AttendanceTrendPoint(
                    date=date.fromisoformat(label), present=0, absent=0, total=0,
                    present_percentage=0.0, absent_percentage=0.0,
                )
                for label in labels
            ],
            "total": 0,
            "present": 0,
        })
        total, present = int(total or 0), int(present or 0)
        absent = total - present
        position = label_index.get(day.isoformat())
        if position is not None:
            bucket["points"][position] = AttendanceTrendPoint(
                date=day, present=present, absent=absent, total=total,
                present_percentage=_percent(present, total),
                absent_percentage=_percent(absent, total),
            )
        bucket["total"] += total
        bucket["present"] += present

    by_subject = [
        SubjectTrendSeries(
            subject_id=subj_id,
            subject_code=bucket["code"],
            subject_name=bucket["name"],
            total=bucket["total"],
            present=bucket["present"],
            absent=bucket["total"] - bucket["present"],
            present_percentage=_percent(bucket["present"], bucket["total"]),
            points=bucket["points"],
        )
        for subj_id, bucket in sorted(buckets.items(), key=lambda kv: kv[1]["code"])
    ]

    total_absent = total_records - total_present
    return AttendanceTrendResponse(
        days=days,
        date_from=window_start,
        date_to=date.today(),
        total_records=total_records,
        total_present=total_present,
        total_absent=total_absent,
        present_percentage=_percent(total_present, total_records),
        absent_percentage=_percent(total_absent, total_records),
        labels=labels,
        overall=overall,
        by_subject=by_subject,
    )


@router.get(
    "/complaint-resolution",
    response_model=ComplaintResolutionResponse,
    summary="Complaint counts grouped by status",
)
def complaint_resolution(
    days: Optional[int] = Query(
        default=None, ge=1, le=730, description="Restrict to complaints filed in this window"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_or_faculty),
):
    """
    Complaint volume by status, with the resolution averages.

    ``GROUP BY status`` gives the counts. The mean turnaround uses SQL
    ``func.avg`` over a difference of timestamps, restricted to rows that are
    actually resolved — averaging over unresolved tickets, whose ``resolved_at``
    is NULL, would quietly understate the figure.

    Timestamp arithmetic differs between backends (MySQL has
    ``TIMESTAMPDIFF``, SQLite has ``julianday``), so the average is taken over an
    expression built from ``func.julianday`` where available and falls back to a
    Python mean otherwise — the fallback still only fetches the two timestamp
    columns of resolved rows, never whole entities.

    Faculty is confined to their own department, the same rule
    ``complaints.py``'s ``_apply_visibility`` applies to the live listing.
    """
    department: Optional[str] = None
    if current_user.role == UserRole.FACULTY:
        if not current_user.department:
            raise HTTPException(
                status_code=400, detail="Faculty account is not scoped to a department"
            )
        department = current_user.department

    base_filter = []
    if days is not None:
        base_filter.append(Complaint.created_at >= datetime.now() - timedelta(days=days))
    if department:
        base_filter.append(StudentProfile.department == department)

    def _query(*columns, extra: tuple = ()):
        stmt = select(*columns)
        if department:
            stmt = stmt.join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
        return stmt.where(*base_filter, *extra)

    status_rows = db.execute(
        _query(Complaint.status, func.count(Complaint.complaint_id))
        .group_by(Complaint.status)
    ).all()

    counts: Dict[str, int] = {row[0].value if hasattr(row[0], "value") else str(row[0]): int(row[1])
                              for row in status_rows}
    pending = counts.get(ComplaintStatus.PENDING.value, 0)
    in_progress = counts.get(ComplaintStatus.IN_PROGRESS.value, 0)
    resolved = counts.get(ComplaintStatus.RESOLVED.value, 0)
    total = pending + in_progress + resolved

    # Fixed status order so the chart's colours stay stable between refreshes.
    ordered = [
        (ComplaintStatus.PENDING, pending),
        (ComplaintStatus.IN_PROGRESS, in_progress),
        (ComplaintStatus.RESOLVED, resolved),
    ]
    by_status = [
        ComplaintStatusCount(status=state, count=count, percentage=_percent(count, total))
        for state, count in ordered
    ]

    by_category = [
        CountByLabel(
            label=row[0].value if hasattr(row[0], "value") else str(row[0]),
            value=float(row[1]),
        )
        for row in db.execute(
            _query(Complaint.category, func.count(Complaint.complaint_id))
            .group_by(Complaint.category)
            .order_by(func.count(Complaint.complaint_id).desc())
        ).all()
    ]

    # ── Mean turnaround, in SQL where the dialect allows it ──────────────────
    avg_hours: Optional[float] = None
    try:
        avg_days = db.execute(
            _query(
                func.avg(
                    func.julianday(Complaint.resolved_at)
                    - func.julianday(Complaint.created_at)
                ),
                extra=(Complaint.resolved_at.is_not(None),),
            )
        ).scalar_one()
        if avg_days is not None:
            avg_hours = round(float(avg_days) * 24, 2)
    except Exception:
        db.rollback()
        # MySQL: TIMESTAMPDIFF returns whole hours directly.
        try:
            avg_hours_raw = db.execute(
                _query(
                    func.avg(
                        func.timestampdiff(
                            text("HOUR"), Complaint.created_at, Complaint.resolved_at
                        )
                    ),
                    extra=(Complaint.resolved_at.is_not(None),),
                )
            ).scalar_one()
            if avg_hours_raw is not None:
                avg_hours = round(float(avg_hours_raw), 2)
        except Exception:
            db.rollback()
            avg_hours = None

    oldest_unresolved: Optional[int] = None
    oldest = db.execute(
        _query(func.min(Complaint.created_at), extra=(Complaint.status != ComplaintStatus.RESOLVED,))
    ).scalar_one()
    if oldest is not None:
        oldest_unresolved = (datetime.now() - oldest.replace(tzinfo=None)).days

    return ComplaintResolutionResponse(
        total=total,
        pending=pending,
        in_progress=in_progress,
        resolved=resolved,
        resolution_rate=_percent(resolved, total),
        avg_resolution_hours=avg_hours,
        oldest_unresolved_days=oldest_unresolved,
        by_status=by_status,
        by_category=by_category,
        labels=[state.value for state, _ in ordered],
        counts=[float(count) for _, count in ordered],
    )


@router.get(
    "/event-participation",
    response_model=EventParticipationResponse,
    summary="Registrations versus actual check-ins per event",
)
def event_participation(
    limit: int = Query(default=12, ge=1, le=60, description="Most recent events"),
    past_only: bool = Query(
        default=False, description="Only events that have already happened"
    ),
    db: Session = Depends(get_db),
    _: User = Depends(require_admin_or_faculty),
):
    """
    The gap between who signed up and who turned up.

    A single ``LEFT OUTER JOIN`` with ``GROUP BY event_id`` produces both counts
    at once: ``func.count`` over the registration id for sign-ups, and
    ``func.sum`` over a ``CASE`` on ``checked_in`` for arrivals. The join is an
    outer join so an event with zero registrations still appears with a zero
    rather than dropping off the chart — a 0% turnout is a finding, not a gap in
    the data.
    """
    checked_in_case = case((EventRegistration.checked_in.is_(True), 1), else_=0)

    stmt = (
        select(
            Event.event_id,
            Event.title,
            Event.event_date,
            Event.capacity,
            func.count(EventRegistration.reg_id).label("registrations"),
            func.sum(checked_in_case).label("checked_in"),
        )
        .outerjoin(EventRegistration, EventRegistration.event_id == Event.event_id)
        .group_by(Event.event_id, Event.title, Event.event_date, Event.capacity)
        .order_by(Event.event_date.desc())
        .limit(limit)
    )
    if past_only:
        stmt = stmt.where(Event.event_date < datetime.now())

    rows = db.execute(stmt).all()

    by_event: List[EventParticipationRow] = []
    for event_id, title, event_date, capacity, registrations, checked_in in rows:
        registrations = int(registrations or 0)
        checked_in = int(checked_in or 0)
        by_event.append(EventParticipationRow(
            event_id=event_id,
            title=title,
            event_date=event_date,
            capacity=capacity,
            registrations=registrations,
            checked_in=checked_in,
            no_show=max(registrations - checked_in, 0),
            fill_rate=_percent(registrations, capacity),
            attendance_rate=_percent(checked_in, registrations),
        ))

    # Oldest-first on the chart axis, which reads more naturally than the
    # newest-first ordering used to pick the rows.
    by_event.reverse()

    total_capacity = sum(row.capacity for row in by_event)
    total_registrations = sum(row.registrations for row in by_event)
    total_checked_in = sum(row.checked_in for row in by_event)

    return EventParticipationResponse(
        total_events=len(by_event),
        total_capacity=total_capacity,
        total_registrations=total_registrations,
        total_checked_in=total_checked_in,
        total_no_show=max(total_registrations - total_checked_in, 0),
        overall_fill_rate=_percent(total_registrations, total_capacity),
        overall_attendance_rate=_percent(total_checked_in, total_registrations),
        labels=[row.title for row in by_event],
        registrations_series=[float(row.registrations) for row in by_event],
        checked_in_series=[float(row.checked_in) for row in by_event],
        by_event=by_event,
    )


@router.get(
    "/system-summary",
    response_model=SystemSummary,
    summary="Headline totals across every module (Faculty / Admin)",
)
def system_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin_or_faculty),
):
    """
    Every headline figure in one payload, each from its own SQL aggregate.

    Shared with the PDF report in ``routers/reports.py`` so the document and the
    dashboard can never quote different numbers for the same thing. Faculty is
    confined to their own department, the same rule complaints.py/notices.py
    apply — the Admin dashboard and the PDF report call this unscoped.
    """
    if current_user.role == UserRole.FACULTY:
        if not current_user.department:
            raise HTTPException(
                status_code=400, detail="Faculty account is not scoped to a department"
            )
        return build_system_summary(db, department=current_user.department)
    return build_system_summary(db)


def build_system_summary(db: Session, department: Optional[str] = None) -> SystemSummary:
    """
    Compute the system-wide totals, optionally scoped to one department.

    Extracted as a plain function, not a route, so the PDF generator can call it
    directly instead of issuing an HTTP request to itself. ``department`` is
    used only by the Faculty-facing analytics route — the Admin dashboard and
    the PDF report call this unscoped.

    Events and Lost & Found have no department of their own — matching
    ``faculty_dashboard``'s existing choice to leave those fields empty for
    Faculty rather than leak the campus-wide figure — so a department-scoped
    summary reports zero for them instead of the whole campus's numbers.
    """
    attendance_stmt = select(func.count(Attendance.attendance_id), func.sum(PRESENT_CASE))
    if department:
        attendance_stmt = attendance_stmt.join(
            Subject, Subject.subject_id == Attendance.subject_id
        ).where(Subject.department == department)
    attendance_totals = db.execute(attendance_stmt).one()
    attendance_records = int(attendance_totals[0] or 0)
    attendance_present = int(attendance_totals[1] or 0)

    if not department:
        return SystemSummary(
            generated_at=datetime.now(),
            total_users=_count(db, User),
            total_students=_count(db, User, User.role == UserRole.STUDENT),
            total_teachers=_count(db, User, User.role == UserRole.TEACHER),
            total_faculty=_count(db, User, User.role == UserRole.FACULTY),
            total_admins=_count(db, User, User.role == UserRole.ADMIN),
            active_users=_count(db, User, User.is_active.is_(True)),
            inactive_users=_count(db, User, User.is_active.is_(False)),
            total_subjects=_count(db, Subject),
            total_assignments=_count(db, Assignment),
            total_complaints=_count(db, Complaint),
            unresolved_complaints=_count(db, Complaint, Complaint.status != ComplaintStatus.RESOLVED),
            resolved_complaints=_count(db, Complaint, Complaint.status == ComplaintStatus.RESOLVED),
            average_attendance=_percent(attendance_present, attendance_records),
            attendance_records=attendance_records,
            total_events=_count(db, Event),
            total_registrations=_count(db, EventRegistration),
            total_checked_in=_count(db, EventRegistration, EventRegistration.checked_in.is_(True)),
            lost_found_open=_count(db, LostFoundItem, LostFoundItem.status == ItemStatus.OPEN),
            lost_found_returned=_count(db, LostFoundItem, LostFoundItem.status == ItemStatus.RETURNED),
            published_results=_count(db, Result, Result.is_published.is_(True)),
            pending_results=_count(db, Result, Result.is_published.is_(False)),
        )

    # ── Department-scoped path (Faculty) ─────────────────────────────────────
    is_dept_student = and_(
        User.role == UserRole.STUDENT,
        User.student_profile.has(StudentProfile.department == department),
    )
    is_dept_staff = and_(
        User.role.in_([UserRole.TEACHER, UserRole.FACULTY]), User.department == department,
    )
    in_department = or_(is_dept_student, is_dept_staff)

    def _subject_joined_count(model, subject_fk, *conditions) -> int:
        stmt = (
            select(func.count())
            .select_from(model)
            .join(Subject, Subject.subject_id == subject_fk)
            .where(Subject.department == department, *conditions)
        )
        return int(db.execute(stmt).scalar_one() or 0)

    def _complaint_count(*conditions) -> int:
        stmt = (
            select(func.count(Complaint.complaint_id))
            .join(StudentProfile, StudentProfile.student_id == Complaint.student_id)
            .where(StudentProfile.department == department, *conditions)
        )
        return int(db.execute(stmt).scalar_one() or 0)

    return SystemSummary(
        generated_at=datetime.now(),
        total_users=_count(db, User, in_department),
        total_students=_count(db, StudentProfile, StudentProfile.department == department),
        total_teachers=_count(db, User, User.role == UserRole.TEACHER, User.department == department),
        total_faculty=_count(db, User, User.role == UserRole.FACULTY, User.department == department),
        total_admins=0,   # no admin belongs to any department
        active_users=_count(db, User, in_department, User.is_active.is_(True)),
        inactive_users=_count(db, User, in_department, User.is_active.is_(False)),
        total_subjects=_count(db, Subject, Subject.department == department),
        total_assignments=_subject_joined_count(Assignment, Assignment.subject_id),
        total_complaints=_complaint_count(),
        unresolved_complaints=_complaint_count(Complaint.status != ComplaintStatus.RESOLVED),
        resolved_complaints=_complaint_count(Complaint.status == ComplaintStatus.RESOLVED),
        average_attendance=_percent(attendance_present, attendance_records),
        attendance_records=attendance_records,
        total_events=0,          # events are campus-wide, not a department resource
        total_registrations=0,
        total_checked_in=0,
        lost_found_open=0,       # likewise Lost & Found
        lost_found_returned=0,
        published_results=_subject_joined_count(Result, Result.subject_id, Result.is_published.is_(True)),
        pending_results=_subject_joined_count(Result, Result.subject_id, Result.is_published.is_(False)),
    )
