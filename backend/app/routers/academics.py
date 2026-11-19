"""
Academic Module — Subjects, Class Schedules, Attendance, Results, Assignments.

All routes are mounted under ``/api/academics``.

Authorisation model
-------------------
Guards come from ``app.dependencies`` and follow the hierarchical RBAC model
described in the proposal (Student 1 < Teacher 2 < Faculty 3 < Admin 4):

======================================  ===============================
Operation                               Guard
======================================  ===============================
Read subjects / schedule / assignments  ``get_current_user``
Create / edit subjects and schedule     ``require_min_role(FACULTY)``
Mark attendance, enter marks, post      ``require_min_role(TEACHER)``
assignments
Publish results to students             ``RoleChecker([FACULTY, ADMIN])``
======================================  ===============================

Two further rules are enforced *inside* the handlers, because a role check
alone cannot express them:

* **Subject ownership.** A Teacher may only write against subjects assigned to
  them (``_assert_can_edit_subject``). Faculty and Admin bypass this.
* **Row-level scoping.** A Student is confined to their own records by a
  ``WHERE`` clause built into the query, never by filtering after the fetch —
  so there is no window in which another student's rows are in memory.

Query style
-----------
Every read uses SQLAlchemy 2.0 ``select()`` executed through
``db.execute(...)``. Aggregations are pushed into SQL (``func.count``,
``func.sum`` over a portable ``CASE`` expression) so percentage calculations
scale with the dataset instead of loading rows into Python.
"""

from __future__ import annotations

from calendar import monthrange
from collections import defaultdict
from datetime import date as date_type
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from sqlalchemy import Select, and_, case, false, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.clock import now as clock_now
from app.core.config import settings
from app.database import get_db
from app.dependencies import (
    get_current_student_profile,
    get_current_user,
    require_min_role,
    write_audit_log,
)
from app.models import (
    Assignment,
    Attendance,
    AttendanceStatus,
    ClassSchedule,
    DayOfWeek,
    ExamType,
    Result,
    StudentProfile,
    Subject,
    User,
    UserRole,
)
from app.schemas import (
    AssignmentCreate,
    AssignmentResponse,
    AssignmentUpdate,
    AttendanceBulkCreate,
    AttendanceDayPoint,
    AttendanceMonthPoint,
    AttendanceResponse,
    AttendanceSummary,
    AttendanceTimeseries,
    AttendanceUpdate,
    ClassScheduleCreate,
    ClassScheduleResponse,
    ClassScheduleUpdate,
    CountByLabel,
    ExamBreakdown,
    MessageResponse,
    ResultCreate,
    ResultPublishRequest,
    ResultResponse,
    ResultUpdate,
    SemesterPerformance,
    SubjectAttendanceSeries,
    SubjectCreate,
    SubjectPerformance,
    SubjectResponse,
    SubjectUpdate,
)
from app.core.email import notify_low_attendance
from app.utils.attendance_math import classes_can_miss, classes_must_attend, eligibility_note

router = APIRouter(prefix="/academics", tags=["Academics"])

# ── Reusable guards ──────────────────────────────────────────────────────────
staff_or_above = require_min_role(UserRole.TEACHER)     # Teacher, Faculty, Admin
faculty_or_above = require_min_role(UserRole.FACULTY)   # Faculty, Admin

# Portable "1 when Present, else 0" — works on MySQL and SQLite alike, unlike
# a dialect-specific IF().
PRESENT_CASE = case((Attendance.status == AttendanceStatus.PRESENT.value, 1), else_=0)
ABSENT_CASE = case((Attendance.status == AttendanceStatus.ABSENT.value, 1), else_=0)

# Percentage → letter grade, Pokhara University style bands.
GRADE_BANDS: Sequence[tuple[float, str]] = (
    (90, "A"), (85, "A-"), (80, "B+"), (75, "B"), (70, "B-"),
    (65, "C+"), (60, "C"), (55, "C-"), (50, "D+"), (45, "D"), (0, "F"),
)


# ═════════════════════════════════════════════════════════════════════════════
#  HELPERS
# ═════════════════════════════════════════════════════════════════════════════
def _percent(part: int | float, whole: int | float) -> float:
    """Safe percentage, rounded to two decimals."""
    return round(part / whole * 100, 2) if whole else 0.0


def _grade(percentage: float) -> str:
    """Letter grade for a percentage."""
    for floor, letter in GRADE_BANDS:
        if percentage >= floor:
            return letter
    return "F"


def _get_subject_or_404(db: Session, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if subject is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Subject {subject_id} does not exist",
        )
    return subject


def _assert_can_edit_subject(db: Session, subject_id: int, user: User) -> Subject:
    """
    Ownership check for subject-scoped writes.

    Faculty and Admin may act on any subject. A Teacher is restricted to the
    subjects they are assigned to, so one teacher cannot alter another's
    attendance registers or marks.
    """
    subject = _get_subject_or_404(db, subject_id)
    if user.role in (UserRole.FACULTY, UserRole.ADMIN):
        return subject
    if subject.teacher_id != user.user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You are not the teacher assigned to {subject.code}",
        )
    return subject


def _resolve_student(db: Session, student_id: int, current_user: User) -> StudentProfile:
    """
    Resolve a ``{student_id}`` path parameter, enforcing row-level access.

    A Student may only ever address their own profile; any other id returns 403
    rather than 404, because leaking "this id exists" is itself information.
    Admin may address any student. Teacher/Faculty are confined to their own
    department — the same pattern complaints.py and notices.py use — and a
    staff account with no department set fails closed rather than seeing
    every student on campus.
    """
    profile = db.get(StudentProfile, student_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student profile {student_id} does not exist",
        )
    if current_user.role == UserRole.STUDENT:
        if profile.user_id != current_user.user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You may only view your own academic records",
            )
        return profile
    if current_user.role in (UserRole.TEACHER, UserRole.FACULTY):
        if not current_user.department or profile.department != current_user.department:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This student is outside your department",
            )
    return profile


def _department_scoped(stmt: Select, current_user: User, department_column) -> Select:
    """
    Narrow a query to the caller's department for Teacher/Faculty.

    Mirrors ``complaints.py``'s ``_apply_visibility``: a staff account with no
    department set fails closed to an empty result rather than falling
    through to see every student's records.
    """
    if not current_user.department:
        return stmt.where(false())
    return stmt.where(department_column == current_user.department)


def _enrolled_subject_filter(profile: StudentProfile) -> Select:
    """
    The subjects a student is enrolled in.

    There is no explicit enrolment table: enrolment is derived from the
    student's semester, plus the subject's department when one is set. A subject
    with ``department IS NULL`` is treated as open to every department of that
    semester.
    """
    return and_(
        Subject.semester == profile.semester,
        or_(Subject.department.is_(None), Subject.department == profile.department),
    )


def _with_percentage(result: Result) -> ResultResponse:
    """Serialise a Result, filling in the computed percentage field."""
    payload = ResultResponse.model_validate(result)
    payload.percentage = result.percentage
    return payload


# ═════════════════════════════════════════════════════════════════════════════
#  1. SUBJECTS
# ═════════════════════════════════════════════════════════════════════════════
@router.get(
    "/subjects",
    response_model=List[SubjectResponse],
    summary="List subjects, scoped to the caller's role",
)
def list_subjects(
    semester: Optional[int] = Query(default=None, ge=1, le=8),
    department: Optional[str] = Query(default=None, max_length=80),
    teacher_id: Optional[int] = Query(default=None, ge=1),
    all_subjects: bool = Query(
        default=False, description="Staff only: ignore the role-based scope"
    ),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Role-aware subject listing.

    * **Student** → the subjects they are enrolled in (their semester, and their
      department or a department-agnostic subject).
    * **Teacher** → the subjects assigned to them.
    * **Faculty** → their department by default, or everything with
      ``all_subjects=true``.
    * **Admin** → everything.

    Explicit query parameters always win over the implicit scope, which lets an
    administrative screen reuse the same endpoint.
    """
    stmt = select(Subject).options(selectinload(Subject.teacher))

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No student profile is linked to this account",
            )
        stmt = stmt.where(_enrolled_subject_filter(profile))

    elif current_user.role == UserRole.TEACHER:
        stmt = stmt.where(Subject.teacher_id == current_user.user_id)

    elif current_user.role == UserRole.FACULTY and not all_subjects:
        if current_user.department:
            stmt = stmt.where(
                or_(
                    Subject.department == current_user.department,
                    Subject.department.is_(None),
                )
            )

    # Caller-supplied filters, applied on top of the role scope.
    if semester is not None:
        stmt = stmt.where(Subject.semester == semester)
    if department:
        stmt = stmt.where(Subject.department == department)
    if teacher_id is not None:
        stmt = stmt.where(Subject.teacher_id == teacher_id)

    return db.execute(stmt.order_by(Subject.semester, Subject.code)).scalars().all()


@router.get("/subjects/{subject_id}", response_model=SubjectResponse, summary="Get one subject")
def get_subject(
    subject_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = (
        select(Subject)
        .options(selectinload(Subject.teacher))
        .where(Subject.subject_id == subject_id)
    )
    subject = db.execute(stmt).scalar_one_or_none()
    if subject is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Subject {subject_id} does not exist")
    return subject


@router.post(
    "/subjects",
    response_model=SubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a subject (Faculty / Admin)",
)
def create_subject(
    payload: SubjectCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    A Faculty member may only create subjects for **their own** department —
    the same rule ``notices.py`` applies to publishing. Leaving ``department``
    blank as Faculty is interpreted as "my department", not department-agnostic,
    for the same reason: an omission should not default to something wider
    than the caller can see.
    """
    duplicate = db.execute(
        select(Subject.subject_id).where(Subject.code == payload.code)
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Subject code '{payload.code}' is already in use",
        )

    department = payload.department
    if current_user.role == UserRole.FACULTY and current_user.department:
        if department is None:
            department = current_user.department
        elif department != current_user.department:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"You may only create subjects for your own department "
                       f"({current_user.department})",
            )

    # A subject may only be assigned to an account that can actually teach.
    if payload.teacher_id is not None:
        teacher = db.get(User, payload.teacher_id)
        if teacher is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assigned teacher does not exist")
        if teacher.role not in (UserRole.TEACHER, UserRole.FACULTY):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only Teacher or Faculty accounts can be assigned to a subject",
            )

    subject_data = payload.model_dump()
    subject_data["department"] = department
    subject = Subject(**subject_data)
    db.add(subject)
    db.flush()
    write_audit_log(db, current_user, "CREATE", "Subject", subject.subject_id,
                    payload.code, request)
    db.commit()
    db.refresh(subject)
    return subject


@router.put("/subjects/{subject_id}", response_model=SubjectResponse,
            summary="Update a subject (Faculty / Admin)")
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """A Faculty member may only move a subject into their own department."""
    subject = _get_subject_or_404(db, subject_id)
    changes = payload.model_dump(exclude_unset=True)

    if (
        current_user.role == UserRole.FACULTY
        and current_user.department
        and changes.get("department") not in (None, current_user.department)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"You may only set your own department ({current_user.department})",
        )

    if "code" in changes and changes["code"] != subject.code:
        clash = db.execute(
            select(Subject.subject_id).where(Subject.code == changes["code"])
        ).scalar_one_or_none()
        if clash is not None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                f"Subject code '{changes['code']}' is already in use")

    for field, value in changes.items():
        setattr(subject, field, value)
    db.commit()
    db.refresh(subject)
    return subject


@router.delete("/subjects/{subject_id}", response_model=MessageResponse,
               summary="Delete a subject (Faculty / Admin)")
def delete_subject(
    subject_id: int,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """Removes the subject; ON DELETE CASCADE clears its dependent records."""
    subject = _get_subject_or_404(db, subject_id)
    write_audit_log(db, current_user, "DELETE", "Subject", subject_id, subject.code, request)
    db.delete(subject)
    db.commit()
    return MessageResponse(detail=f"Subject {subject.code} deleted")


# ═════════════════════════════════════════════════════════════════════════════
#  2. CLASS SCHEDULE
# ═════════════════════════════════════════════════════════════════════════════
def _detect_schedule_clashes(
    db: Session,
    subject: Subject,
    day_of_week: DayOfWeek,
    time_slot: str,
    room: str,
    exclude_schedule_id: Optional[int] = None,
) -> List[str]:
    """
    Return a human-readable description of every clash a candidate slot causes.

    Three distinct conflicts are checked, because a timetable is only valid if
    all three hold:

    1. **Room clash** — two classes in the same room at the same time.
    2. **Teacher clash** — one teacher expected in two places at once.
    3. **Cohort clash** — two subjects of the same semester *and* department
       scheduled together, which would force students to choose.

    Returning a list rather than raising lets the caller report every problem in
    one 400 instead of making the user fix them one at a time.
    """
    same_slot = (
        select(ClassSchedule)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .options(selectinload(ClassSchedule.subject).selectinload(Subject.teacher))
        .where(
            ClassSchedule.day_of_week == day_of_week,
            ClassSchedule.time_slot == time_slot,
        )
    )
    if exclude_schedule_id is not None:
        same_slot = same_slot.where(ClassSchedule.schedule_id != exclude_schedule_id)

    clashes: List[str] = []
    for existing in db.execute(same_slot).scalars().all():
        other = existing.subject
        if existing.room.strip().lower() == room.strip().lower():
            clashes.append(
                f"Room '{existing.room}' is already booked for {other.code} "
                f"on {day_of_week.value} at {time_slot}"
            )
        if (
            subject.teacher_id is not None
            and other.teacher_id == subject.teacher_id
            and other.subject_id != subject.subject_id
        ):
            teacher_label = other.teacher.email if other.teacher else "the assigned teacher"
            clashes.append(
                f"{teacher_label} is already teaching {other.code} "
                f"on {day_of_week.value} at {time_slot}"
            )
        if (
            other.subject_id != subject.subject_id
            and other.semester == subject.semester
            and other.department == subject.department
        ):
            clashes.append(
                f"Semester {subject.semester} {subject.department or ''} already has "
                f"{other.code} on {day_of_week.value} at {time_slot}".replace("  ", " ")
            )
    return clashes


@router.get(
    "/schedule",
    response_model=List[ClassScheduleResponse],
    summary="Weekly timetable, scoped to the caller's role",
)
def list_schedule(
    semester: Optional[int] = Query(default=None, ge=1, le=8),
    subject_id: Optional[int] = Query(default=None, ge=1),
    day_of_week: Optional[DayOfWeek] = None,
    department: Optional[str] = Query(default=None, max_length=80),
    teacher_id: Optional[int] = Query(default=None, ge=1),
    all_slots: bool = Query(default=False, description="Staff only: ignore the role scope"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    * **Student** → the timetable of the subjects they are enrolled in.
    * **Teacher** → the slots for the subjects they teach.
    * **Faculty / Admin** → everything, filterable by semester, subject or day.
    """
    stmt = (
        select(ClassSchedule)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .options(selectinload(ClassSchedule.subject).selectinload(Subject.teacher))
    )

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "No student profile is linked to this account")
        stmt = stmt.where(_enrolled_subject_filter(profile))
    elif current_user.role == UserRole.TEACHER and not all_slots:
        stmt = stmt.where(Subject.teacher_id == current_user.user_id)

    elif current_user.role == UserRole.FACULTY and not all_slots:
        # Faculty sees their department by default (or department-agnostic subjects)
        if current_user.department:
            stmt = stmt.where(
                or_(
                    Subject.department == current_user.department,
                    Subject.department.is_(None),
                )
            )

    # department / teacher filters are privileged: Faculty/Admin (or an
    # explicit `all_slots=true` staff request) may narrow the result set.
    if department is not None:
        if current_user.role not in (UserRole.FACULTY, UserRole.ADMIN) and not all_slots:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed to filter by department")
        stmt = stmt.where(Subject.department == department)
    if teacher_id is not None:
        if current_user.role not in (UserRole.FACULTY, UserRole.ADMIN) and not all_slots:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Not allowed to filter by teacher")
        stmt = stmt.where(Subject.teacher_id == teacher_id)

    if semester is not None:
        stmt = stmt.where(Subject.semester == semester)
    if subject_id is not None:
        stmt = stmt.where(ClassSchedule.subject_id == subject_id)
    if day_of_week is not None:
        stmt = stmt.where(ClassSchedule.day_of_week == day_of_week)

    return db.execute(
        stmt.order_by(ClassSchedule.time_slot, ClassSchedule.day_of_week)
    ).scalars().all()


@router.post(
    "/schedule",
    response_model=ClassScheduleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a timetable block, rejecting clashes (Faculty / Admin)",
)
def create_schedule(
    payload: ClassScheduleCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Create a weekly block after verifying it introduces no room, teacher or
    cohort conflict. Any conflict yields **400 Bad Request** listing every
    problem found.
    """
    subject = _get_subject_or_404(db, payload.subject_id)

    # Normalize incoming room value: allow omitted or blank and treat as None
    requested_room = (payload.room or "").strip() if hasattr(payload, 'room') else ""
    requested_room = requested_room or None

    # Exact duplicate of an existing block for this subject.
    duplicate = db.execute(
        select(ClassSchedule.schedule_id).where(
            ClassSchedule.subject_id == payload.subject_id,
            ClassSchedule.day_of_week == payload.day_of_week,
            ClassSchedule.time_slot == payload.time_slot,
        )
    ).scalar_one_or_none()
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{subject.code} is already scheduled for that day and time slot",
        )

    # Prevent the same subject appearing more than once on the same day
    existing_same_day = db.execute(
        select(ClassSchedule.schedule_id)
        .where(
            ClassSchedule.subject_id == payload.subject_id,
            ClassSchedule.day_of_week == payload.day_of_week,
        )
    ).scalar_one_or_none()
    if existing_same_day is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{subject.code} already has a slot on {payload.day_of_week}."
        )

    # Enforce consistent room assignment for a subject: every schedule row for
    # the same subject must use the same room. If the subject already has a
    # room, the requested room (if any) must match. Otherwise the server will
    # allocate or adopt a canonical room for the (department, semester) pair.
    other_room = db.execute(
        select(ClassSchedule.room)
        .where(ClassSchedule.subject_id == payload.subject_id)
        .limit(1)
    ).scalar_one_or_none()
    if other_room is not None and requested_room is not None and other_room.strip().lower() != requested_room.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Room mismatch for {subject.code}: existing room {other_room}, "
                f"tried to schedule in {requested_room}. Keep a single room per subject."
            ),
        )

    # Enforce a fixed room per (department, semester) pair. The first slot
    # created for a given department+semester establishes the canonical room;
    # subsequent slots for that pair must use the same room. This avoids the
    # situation where a semester's classes appear across different rooms.
    pair_room = db.execute(
        select(ClassSchedule.room)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .where(Subject.semester == subject.semester,
               Subject.department == subject.department)
        .limit(1)
    ).scalar_one_or_none()

    # Decide the room to use for this new slot. Priority:
    # 1. If the subject already has a room, use it.
    # 2. If a room was requested, use it (after checks above).
    # 3. If a canonical pair_room exists, adopt it.
    # 4. Otherwise allocate a deterministic room name and ensure it isn't
    #    already claimed by another (semester, department) pair.
    assigned_room = None
    if other_room is not None:
        assigned_room = other_room
    elif requested_room is not None:
        assigned_room = requested_room
    elif pair_room is not None:
        assigned_room = pair_room
    else:
        # Compute a base room token like 'BCA-3' or 'GEN-3' and ensure it's unique
        base = f"{(subject.department or 'GEN').upper()}-{subject.semester}"
        candidate = base
        suffix = 1
        # If candidate is already claimed by a different pair, increment suffix
        while True:
            other_pair = (
                select(Subject.semester, Subject.department)
                .select_from(ClassSchedule)
                .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
                .where(func.lower(ClassSchedule.room) == candidate.strip().lower())
                .limit(1)
            )
            row = db.execute(other_pair).one_or_none()
            if row is None:
                assigned_room = candidate
                break
            existing_semester, existing_dept = row[0], row[1]
            if (existing_semester == subject.semester and (existing_dept or "") == (subject.department or "")):
                assigned_room = candidate
                break
            suffix += 1
            candidate = f"{base}-{suffix}"

    # If no canonical room exists yet for this (department, semester) pair,
    # prevent claiming a room that's already been claimed by a different
    # department+semester combination. This keeps the mapping one-to-one so
    # faculties/semesters don't inadvertently share canonical rooms.
    if pair_room is None:
        other_pair = (
            select(Subject.semester, Subject.department)
            .select_from(ClassSchedule)
            .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
            .where(func.lower(ClassSchedule.room) == payload.room.strip().lower())
            .limit(1)
        )
        row = db.execute(other_pair).one_or_none()
        if row is not None:
            existing_semester, existing_dept = row[0], row[1]
            if (existing_semester != subject.semester
                    or (existing_dept or "") != (subject.department or "")):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Room {payload.room} is already assigned to Semester {existing_semester} "
                        f"{existing_dept or ''}; choose a different room for Semester {subject.semester} "
                        f"{subject.department or ''}."
                    ),
                )

    clashes = _detect_schedule_clashes(
        db, subject, payload.day_of_week, payload.time_slot, assigned_room
    )
    if clashes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Schedule conflict — " + "; ".join(clashes),
        )

    # Persist using the assigned room.
    slot_data = payload.model_dump()
    slot_data["room"] = assigned_room
    slot = ClassSchedule(**slot_data)
    db.add(slot)
    db.flush()
    write_audit_log(db, current_user, "CREATE", "ClassSchedule", slot.schedule_id,
                    f"{subject.code} {payload.day_of_week.value} {payload.time_slot}", request)
    db.commit()
    db.refresh(slot)
    return slot


@router.post(
    "/schedule/check-clash",
    response_model=MessageResponse,
    summary="Dry-run a timetable block without saving it (Faculty / Admin)",
)
def check_schedule_clash(
    payload: ClassScheduleCreate,
    db: Session = Depends(get_db),
    _: User = Depends(faculty_or_above),
):
    """
    Validate a candidate block and report conflicts without writing anything.
    Lets the UI warn the user before they press Save.
    """
    subject = _get_subject_or_404(db, payload.subject_id)

    # Mirror the server-side assignment logic: determine which room a real
    # create call would end up using and run clash detection against it.
    requested_room = (payload.room or "").strip() if hasattr(payload, 'room') else ""
    requested_room = requested_room or None

    pair_room = db.execute(
        select(ClassSchedule.room)
        .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
        .where(Subject.semester == subject.semester,
               Subject.department == subject.department)
        .limit(1)
    ).scalar_one_or_none()

    if pair_room is not None:
        assigned_room = pair_room
    elif requested_room is not None:
        assigned_room = requested_room
    else:
        base = f"{(subject.department or 'GEN').upper()}-{subject.semester}"
        candidate = base
        suffix = 1
        while True:
            other_pair = (
                select(Subject.semester, Subject.department)
                .select_from(ClassSchedule)
                .join(Subject, Subject.subject_id == ClassSchedule.subject_id)
                .where(func.lower(ClassSchedule.room) == candidate.strip().lower())
                .limit(1)
            )
            row = db.execute(other_pair).one_or_none()
            if row is None:
                assigned_room = candidate
                break
            existing_semester, existing_dept = row[0], row[1]
            if (existing_semester == subject.semester and (existing_dept or "") == (subject.department or "")):
                assigned_room = candidate
                break
            suffix += 1
            candidate = f"{base}-{suffix}"

    clashes = _detect_schedule_clashes(
        db, subject, payload.day_of_week, payload.time_slot, assigned_room
    )
    if clashes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Schedule conflict — " + "; ".join(clashes),
        )
    return MessageResponse(detail="No conflict — this slot is available")


@router.put("/schedule/{schedule_id}", response_model=ClassScheduleResponse,
            summary="Move a timetable block (Faculty / Admin)")
def update_schedule(
    schedule_id: int,
    payload: ClassScheduleUpdate,
    db: Session = Depends(get_db),
    _: User = Depends(faculty_or_above),
):
    """Re-runs clash detection against the new position, ignoring itself."""
    slot = db.get(ClassSchedule, schedule_id)
    if slot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Schedule block {schedule_id} does not exist")

    changes = payload.model_dump(exclude_unset=True)
    target_day = changes.get("day_of_week", slot.day_of_week)
    target_slot = changes.get("time_slot", slot.time_slot)
    target_room = changes.get("room", slot.room)

    clashes = _detect_schedule_clashes(
        db, slot.subject, target_day, target_slot, target_room,
        exclude_schedule_id=schedule_id,
    )
    if clashes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Schedule conflict — " + "; ".join(clashes))

    for field, value in changes.items():
        setattr(slot, field, value)
    db.commit()
    db.refresh(slot)
    return slot


@router.delete("/schedule/{schedule_id}", response_model=MessageResponse,
               summary="Delete a timetable block (Faculty / Admin)")
def delete_schedule(
    schedule_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(faculty_or_above),
):
    slot = db.get(ClassSchedule, schedule_id)
    if slot is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Schedule block {schedule_id} does not exist")
    db.delete(slot)
    db.commit()
    return MessageResponse(detail="Timetable block deleted")


# ═════════════════════════════════════════════════════════════════════════════
#  3. ATTENDANCE
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/attendance",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Bulk insert/update attendance for one subject and date (Teacher+)",
)
def mark_attendance(
    payload: AttendanceBulkCreate,
    request: Request,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Idempotent bulk upsert for a whole class.

    Re-submitting the same subject and date **overwrites** the previous marks
    rather than failing on the ``(student_id, subject_id, date)`` unique
    constraint, so a teacher can correct a mistake through the same route they
    used to create it.

    Any student pushed below the attendance threshold by this submission gets a
    warning email, dispatched as a background task so a slow mail server never
    delays the response.
    """
    subject = _assert_can_edit_subject(db, payload.subject_id, current_user)

    if not payload.records:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "At least one attendance record is required")
    if payload.date > date_type.today():
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Attendance cannot be marked for a future date")

    submitted_ids = [item.student_id for item in payload.records]
    if len(submitted_ids) != len(set(submitted_ids)):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "The submission contains duplicate student ids")

    # Validate every id in one round trip instead of one query per student.
    known_ids = set(
        db.execute(
            select(StudentProfile.student_id)
            .where(StudentProfile.student_id.in_(submitted_ids))
        ).scalars().all()
    )
    unknown = sorted(set(submitted_ids) - known_ids)
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown student id(s): {', '.join(map(str, unknown))}",
        )

    existing: Dict[int, Attendance] = {
        row.student_id: row
        for row in db.execute(
            select(Attendance).where(
                Attendance.subject_id == payload.subject_id,
                Attendance.date == payload.date,
                Attendance.student_id.in_(submitted_ids),
            )
        ).scalars().all()
    }

    created = updated = 0
    newly_absent: List[int] = []
    for item in payload.records:
        row = existing.get(item.student_id)
        if row is not None:
            if row.status != item.status:
                row.status = item.status
                row.marked_by = current_user.user_id
                updated += 1
        else:
            db.add(Attendance(
                student_id=item.student_id,
                subject_id=payload.subject_id,
                date=payload.date,
                status=item.status,
                marked_by=current_user.user_id,
            ))
            created += 1
        if item.status == AttendanceStatus.ABSENT:
            newly_absent.append(item.student_id)

    write_audit_log(
        db, current_user, "MARK_ATTENDANCE", "Attendance", payload.subject_id,
        f"{subject.code} {payload.date} created={created} updated={updated}", request,
    )
    db.commit()

    # Threshold warnings, computed after the commit so the figures are final.
    for student_id in newly_absent:
        totals = db.execute(
            select(func.count(Attendance.attendance_id), func.sum(PRESENT_CASE))
            .where(
                Attendance.student_id == student_id,
                Attendance.subject_id == payload.subject_id,
            )
        ).one()
        held, present = int(totals[0] or 0), int(totals[1] or 0)
        percentage = _percent(present, held)
        if held and percentage < settings.ATTENDANCE_THRESHOLD:
            profile = db.get(StudentProfile, student_id)
            if profile is not None and profile.user is not None:
                background.add_task(
                    notify_low_attendance, profile.user.email, subject.name, percentage
                )

    return MessageResponse(
        detail=f"Attendance saved for {subject.code} on {payload.date} "
               f"({created} new, {updated} updated)"
    )


@router.get(
    "/attendance",
    response_model=List[AttendanceResponse],
    summary="Raw attendance records",
)
def list_attendance(
    student_id: Optional[int] = Query(default=None, ge=1),
    subject_id: Optional[int] = Query(default=None, ge=1),
    date_from: Optional[date_type] = None,
    date_to: Optional[date_type] = None,
    attendance_status: Optional[AttendanceStatus] = Query(default=None, alias="status"),
    limit: int = Query(default=500, ge=1, le=2000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Flat record list.

    A Student is scoped to their own rows by the query. Teacher/Faculty are
    confined to their own department — matching complaints.py/notices.py —
    rather than being able to pull any student's raw attendance by id. Admin
    is unrestricted.
    """
    stmt = select(Attendance).options(selectinload(Attendance.subject))

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "No student profile is linked to this account")
        stmt = stmt.where(Attendance.student_id == profile.student_id)
    elif current_user.role in (UserRole.TEACHER, UserRole.FACULTY):
        stmt = stmt.join(
            StudentProfile, StudentProfile.student_id == Attendance.student_id
        )
        stmt = _department_scoped(stmt, current_user, StudentProfile.department)
        if student_id is not None:
            stmt = stmt.where(Attendance.student_id == student_id)
    elif student_id is not None:
        stmt = stmt.where(Attendance.student_id == student_id)

    if subject_id is not None:
        stmt = stmt.where(Attendance.subject_id == subject_id)
    if date_from is not None:
        stmt = stmt.where(Attendance.date >= date_from)
    if date_to is not None:
        stmt = stmt.where(Attendance.date <= date_to)
    if attendance_status is not None:
        stmt = stmt.where(Attendance.status == attendance_status)

    return db.execute(
        stmt.order_by(Attendance.date.desc(), Attendance.subject_id).limit(limit)
    ).scalars().all()


@router.get(
    "/attendance/summary",
    response_model=List[AttendanceSummary],
    summary="Attendance percentage per subject",
)
def attendance_summary(
    student_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Compact per-subject view — held, attended, percentage, risk flag."""
    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "No student profile is linked to this account")
        target = profile.student_id
    else:
        if student_id is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "student_id is required for staff accounts")
        target = _resolve_student(db, student_id, current_user).student_id

    rows = db.execute(
        select(
            Subject.subject_id,
            Subject.name,
            Subject.code,
            func.count(Attendance.attendance_id).label("held"),
            func.sum(PRESENT_CASE).label("present"),
        )
        .join(Attendance, Attendance.subject_id == Subject.subject_id)
        .where(Attendance.student_id == target)
        .group_by(Subject.subject_id, Subject.name, Subject.code)
        .order_by(Subject.code)
    ).all()

    output: List[AttendanceSummary] = []
    for subject_id_, name, code, held, present in rows:
        held, present = int(held or 0), int(present or 0)
        percentage = _percent(present, held)
        threshold = settings.ATTENDANCE_THRESHOLD
        output.append(AttendanceSummary(
            subject_id=subject_id_, subject_name=name, subject_code=code,
            total_classes=held, attended=present, percentage=percentage,
            below_threshold=percentage < threshold,
            can_miss=classes_can_miss(present, held, threshold),
            must_attend=classes_must_attend(present, held, threshold),
            note=eligibility_note(present, held, threshold),
        ))
    return output


@router.get(
    "/attendance/student/{student_id}",
    response_model=AttendanceTimeseries,
    summary="Attendance shaped for categorical timeseries analysis",
)
def attendance_timeseries(
    student_id: int,
    date_from: Optional[date_type] = Query(default=None, description="Inclusive lower bound"),
    date_to: Optional[date_type] = Query(default=None, description="Inclusive upper bound"),
    subject_id: Optional[int] = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Attendance pre-aggregated into the four series the dashboard charts need.

    ``by_date``      one point per class date across all subjects (line chart)
    ``by_month``     semester trend, grouped by calendar month (line chart)
    ``by_subject``   categorical breakdown, each carrying its own date series
                     (grouped bar chart / per-subject sparkline)
    ``status_split`` Present vs Absent totals (doughnut chart)

    All three groupings are produced by ``GROUP BY`` in SQL rather than by
    iterating rows in Python, so the response cost is independent of how many
    individual marks exist. The composite indexes ``(student_id, subject_id)``
    and ``(subject_id, date)`` declared on the model serve these queries.

    Access: a Student may only request their own ``student_id``; staff may
    request any.
    """
    profile = _resolve_student(db, student_id, current_user)
    threshold = settings.ATTENDANCE_THRESHOLD

    def scoped(stmt: Select) -> Select:
        """Apply the shared student/date/subject filters to a select()."""
        stmt = stmt.where(Attendance.student_id == profile.student_id)
        if date_from is not None:
            stmt = stmt.where(Attendance.date >= date_from)
        if date_to is not None:
            stmt = stmt.where(Attendance.date <= date_to)
        if subject_id is not None:
            stmt = stmt.where(Attendance.subject_id == subject_id)
        return stmt

    # ── Series 1: one point per date ─────────────────────────────────────────
    by_date_rows = db.execute(
        scoped(
            select(
                Attendance.date,
                func.count(Attendance.attendance_id),
                func.sum(PRESENT_CASE),
                func.sum(ABSENT_CASE),
            )
        ).group_by(Attendance.date).order_by(Attendance.date)
    ).all()

    by_date = [
        AttendanceDayPoint(
            date=day, present=int(present or 0), absent=int(absent or 0),
            total=int(total or 0), percentage=_percent(int(present or 0), int(total or 0)),
        )
        for day, total, present, absent in by_date_rows
    ]

    # ── Series 2: monthly trend ──────────────────────────────────────────────
    # Grouped in Python from the already-fetched daily series: it is a handful of
    # rows, and this keeps the query dialect-neutral (no DATE_FORMAT / strftime).
    monthly: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {"present": 0, "absent": 0, "total": 0}
    )
    for point in by_date:
        bucket = monthly[point.date.strftime("%Y-%m")]
        bucket["present"] += point.present
        bucket["absent"] += point.absent
        bucket["total"] += point.total

    by_month = [
        AttendanceMonthPoint(
            period=period, present=values["present"], absent=values["absent"],
            total=values["total"], percentage=_percent(values["present"], values["total"]),
        )
        for period, values in sorted(monthly.items())
    ]

    # ── Series 3: categorical breakdown by subject ───────────────────────────
    subject_rows = db.execute(
        scoped(
            select(
                Subject.subject_id,
                Subject.code,
                Subject.name,
                func.count(Attendance.attendance_id),
                func.sum(PRESENT_CASE),
                func.sum(ABSENT_CASE),
            ).join(Subject, Subject.subject_id == Attendance.subject_id)
        )
        .group_by(Subject.subject_id, Subject.code, Subject.name)
        .order_by(Subject.code)
    ).all()

    # Per-subject date points, fetched in one grouped query and then bucketed.
    per_subject_points: Dict[int, List[AttendanceDayPoint]] = defaultdict(list)
    for subj_id, day, total, present, absent in db.execute(
        scoped(
            select(
                Attendance.subject_id,
                Attendance.date,
                func.count(Attendance.attendance_id),
                func.sum(PRESENT_CASE),
                func.sum(ABSENT_CASE),
            )
        ).group_by(Attendance.subject_id, Attendance.date)
         .order_by(Attendance.subject_id, Attendance.date)
    ).all():
        per_subject_points[subj_id].append(AttendanceDayPoint(
            date=day, present=int(present or 0), absent=int(absent or 0),
            total=int(total or 0), percentage=_percent(int(present or 0), int(total or 0)),
        ))

    by_subject: List[SubjectAttendanceSeries] = []
    for subj_id, code, name, held, present, absent in subject_rows:
        held, present, absent = int(held or 0), int(present or 0), int(absent or 0)
        percentage = _percent(present, held)
        by_subject.append(SubjectAttendanceSeries(
            subject_id=subj_id, subject_code=code, subject_name=name,
            total_classes=held, attended=present, absent=absent,
            percentage=percentage, below_threshold=percentage < threshold,
            can_miss=classes_can_miss(present, held, threshold),
            must_attend=classes_must_attend(present, held, threshold),
            note=eligibility_note(present, held, threshold),
            points=per_subject_points.get(subj_id, []),
        ))

    # ── Overall totals ───────────────────────────────────────────────────────
    total_classes = sum(s.total_classes for s in by_subject)
    total_present = sum(s.attended for s in by_subject)
    total_absent = sum(s.absent for s in by_subject)
    overall = _percent(total_present, total_classes)

    return AttendanceTimeseries(
        student_id=profile.student_id,
        roll_no=profile.roll_no,
        full_name=profile.full_name,
        semester=profile.semester,
        department=profile.department,
        threshold=threshold,
        date_from=by_date[0].date if by_date else date_from,
        date_to=by_date[-1].date if by_date else date_to,
        total_classes=total_classes,
        total_present=total_present,
        total_absent=total_absent,
        overall_percentage=overall,
        # Eligible only if no individual subject is below the threshold.
        eligible=bool(by_subject) and all(not s.below_threshold for s in by_subject),
        by_date=by_date,
        by_month=by_month,
        by_subject=by_subject,
        status_split=[
            CountByLabel(label="Present", value=float(total_present)),
            CountByLabel(label="Absent", value=float(total_absent)),
        ],
    )


@router.put("/attendance/{attendance_id}", response_model=AttendanceResponse,
            summary="Correct a single attendance mark (Teacher+)")
def update_attendance(
    attendance_id: int,
    payload: AttendanceUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    record = db.get(Attendance, attendance_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Attendance record {attendance_id} does not exist")
    _assert_can_edit_subject(db, record.subject_id, current_user)
    record.status = payload.status
    record.marked_by = current_user.user_id
    db.commit()
    db.refresh(record)
    return record


# ═════════════════════════════════════════════════════════════════════════════
#  4. RESULTS
# ═════════════════════════════════════════════════════════════════════════════
@router.post(
    "/results",
    response_model=ResultResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Enter marks — created unpublished (Teacher+)",
)
def create_result(
    payload: ResultCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Record marks for one student, subject and exam type.

    The row is always created with ``is_published = False``. A Teacher can enter
    and correct marks freely, but they stay invisible to the student until a
    Faculty member publishes them via ``PUT /academics/results/{id}/publish``.
    That separation is the whole point of the flag, so this endpoint does not
    accept a publish state from the client.

    Re-posting the same triple updates the existing row instead of violating the
    ``(student_id, subject_id, exam_type)`` unique constraint. Re-entering marks
    also **revokes publication**, so a student can never see a stale figure.
    """
    _assert_can_edit_subject(db, payload.subject_id, current_user)

    if db.get(StudentProfile, payload.student_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Student profile {payload.student_id} does not exist")
    if payload.marks > payload.max_marks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Marks ({payload.marks}) cannot exceed the maximum "
                   f"({payload.max_marks})",
        )

    existing = db.execute(
        select(Result).where(
            Result.student_id == payload.student_id,
            Result.subject_id == payload.subject_id,
            Result.exam_type == payload.exam_type,
        )
    ).scalar_one_or_none()

    if existing is not None:
        existing.marks = payload.marks
        existing.max_marks = payload.max_marks
        existing.is_published = False       # a changed mark must be re-approved
        existing.published_at = None
        existing.published_by = None
        result = existing
        action = "UPDATE_MARKS"
    else:
        result = Result(**payload.model_dump(), is_published=False)
        db.add(result)
        action = "ENTER_MARKS"

    write_audit_log(
        db, current_user, action, "Result", payload.student_id,
        f"subject={payload.subject_id} {payload.exam_type.value} "
        f"{payload.marks}/{payload.max_marks}", request,
    )
    db.commit()
    db.refresh(result)
    return _with_percentage(result)


@router.get("/results", response_model=List[ResultResponse], summary="List results")
def list_results(
    student_id: Optional[int] = Query(default=None, ge=1),
    subject_id: Optional[int] = Query(default=None, ge=1),
    exam_type: Optional[ExamType] = None,
    published_only: Optional[bool] = Query(
        default=None, description="Staff only: filter by publication state"
    ),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=1000, ge=1, le=5000),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Students receive **only their own published** results — both conditions are
    part of the SQL, so an unpublished mark is never loaded into memory for a
    student request. Staff see everything and may filter by publication state.

    ``skip``/``limit`` match the convention used by the other list endpoints.
    The window matters here more than elsewhere: unfiltered, this table is the
    largest the API serves (one row per student per subject per exam), and
    returning all of it took about thirty seconds — long enough that the caller
    reads it as a hang rather than a slow answer. The default of 1000 clears the
    largest realistic filtered query, a whole subject's marks, by roughly double.
    """
    stmt = select(Result).options(selectinload(Result.subject))

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "No student profile is linked to this account")
        stmt = stmt.where(
            Result.student_id == profile.student_id,
            Result.is_published.is_(True),
        )
    else:
        if current_user.role in (UserRole.TEACHER, UserRole.FACULTY):
            # Confined to their own department, the same as
            # complaints.py/notices.py — not open to any student id a staff
            # caller cares to ask for.
            stmt = stmt.join(
                StudentProfile, StudentProfile.student_id == Result.student_id
            )
            stmt = _department_scoped(stmt, current_user, StudentProfile.department)
        if student_id is not None:
            stmt = stmt.where(Result.student_id == student_id)
        if published_only is not None:
            stmt = stmt.where(Result.is_published.is_(published_only))

    if subject_id is not None:
        stmt = stmt.where(Result.subject_id == subject_id)
    if exam_type is not None:
        stmt = stmt.where(Result.exam_type == exam_type)

    stmt = stmt.order_by(Result.created_at.desc()).offset(skip).limit(limit)
    rows = db.execute(stmt).scalars().all()
    return [_with_percentage(row) for row in rows]


@router.get(
    "/results/student/{student_id}",
    response_model=SemesterPerformance,
    summary="Aggregated semester performance",
)
def semester_performance(
    student_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Roll every result for a student up into a semester report: per-subject
    totals with a letter grade, a per-exam-type breakdown for trend charting,
    and the overall aggregate.

    A Student sees only published results, so the percentage they read always
    matches the marks they can actually see. Staff see everything, plus a
    ``pending_publication`` count of entered-but-unapproved rows.
    """
    profile = _resolve_student(db, student_id, current_user)
    is_student = current_user.role == UserRole.STUDENT

    stmt = (
        select(Result)
        .options(selectinload(Result.subject))
        .where(Result.student_id == profile.student_id)
    )
    if is_student:
        stmt = stmt.where(Result.is_published.is_(True))
    rows = db.execute(stmt).scalars().all()

    pending = 0 if is_student else int(db.execute(
        select(func.count(Result.result_id)).where(
            Result.student_id == profile.student_id,
            Result.is_published.is_(False),
        )
    ).scalar_one() or 0)

    # Group by subject, keeping each exam entry for the breakdown.
    grouped: Dict[int, Dict] = {}
    for row in rows:
        bucket = grouped.setdefault(row.subject_id, {
            "subject": row.subject, "obtained": 0.0, "total": 0.0, "exams": [],
        })
        bucket["obtained"] += row.marks
        bucket["total"] += row.max_marks
        bucket["exams"].append(ExamBreakdown(
            exam_type=row.exam_type, marks=row.marks,
            max_marks=row.max_marks, percentage=row.percentage,
        ))

    by_subject: List[SubjectPerformance] = []
    for subject_id_, bucket in grouped.items():
        subject = bucket["subject"]
        percentage = _percent(bucket["obtained"], bucket["total"])
        by_subject.append(SubjectPerformance(
            subject_id=subject_id_,
            subject_code=subject.code if subject else f"#{subject_id_}",
            subject_name=subject.name if subject else "Unknown subject",
            credit_hours=subject.credit_hours if subject else None,
            obtained=round(bucket["obtained"], 2),
            total=round(bucket["total"], 2),
            percentage=percentage,
            grade=_grade(percentage),
            exams=sorted(bucket["exams"], key=lambda e: e.exam_type.value),
        ))
    by_subject.sort(key=lambda s: s.subject_code)

    # Average percentage per exam type — the result-trend series.
    exam_totals: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"obtained": 0.0, "total": 0.0}
    )
    for row in rows:
        exam_totals[row.exam_type.value]["obtained"] += row.marks
        exam_totals[row.exam_type.value]["total"] += row.max_marks

    exam_order = [e.value for e in ExamType]
    by_exam_type = [
        CountByLabel(label=label, value=_percent(values["obtained"], values["total"]))
        for label, values in sorted(
            exam_totals.items(),
            key=lambda kv: exam_order.index(kv[0]) if kv[0] in exam_order else 99,
        )
    ]

    total_obtained = round(sum(s.obtained for s in by_subject), 2)
    total_max = round(sum(s.total for s in by_subject), 2)
    overall = _percent(total_obtained, total_max)
    ranked = sorted(by_subject, key=lambda s: s.percentage, reverse=True)

    return SemesterPerformance(
        student_id=profile.student_id,
        roll_no=profile.roll_no,
        full_name=profile.full_name,
        semester=profile.semester,
        department=profile.department,
        subjects_graded=len(by_subject),
        total_obtained=total_obtained,
        total_max=total_max,
        overall_percentage=overall,
        overall_grade=_grade(overall),
        best_subject=ranked[0].subject_code if ranked else None,
        weakest_subject=ranked[-1].subject_code if ranked else None,
        pending_publication=pending,
        by_subject=by_subject,
        by_exam_type=by_exam_type,
    )


@router.put(
    "/results/{result_id}/publish",
    response_model=ResultResponse,
    summary="Publish or retract one result (Faculty / Admin)",
)
def publish_result(
    result_id: int,
    payload: ResultPublishRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Flip the ``is_published`` flag on a single result.

    Deliberately gated at Faculty level: the teacher who entered the marks is
    not the person who releases them, which is the approval step the proposal
    describes ("Faculty members … approve academic entries").
    """
    result = db.get(Result, result_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Result {result_id} does not exist")

    result.is_published = payload.is_published
    result.published_at = clock_now() if payload.is_published else None
    result.published_by = current_user.user_id if payload.is_published else None

    write_audit_log(
        db, current_user,
        "PUBLISH_RESULT" if payload.is_published else "RETRACT_RESULT",
        "Result", result_id, f"subject={result.subject_id}", request,
    )
    db.commit()
    db.refresh(result)
    return _with_percentage(result)


@router.put(
    "/results/publish-batch",
    response_model=MessageResponse,
    summary="Publish or retract a whole subject/exam at once (Faculty / Admin)",
)
def publish_results_batch(
    payload: ResultPublishRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(faculty_or_above),
):
    """
    Bulk publication — the realistic workflow, since marks are released for an
    entire class at once rather than student by student.
    """
    if payload.subject_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "subject_id is required for a batch publish")
    subject = _get_subject_or_404(db, payload.subject_id)

    stmt = select(Result).where(Result.subject_id == payload.subject_id)
    if payload.exam_type is not None:
        stmt = stmt.where(Result.exam_type == payload.exam_type)
    rows = db.execute(stmt).scalars().all()

    if not rows:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            "No results found for that subject and exam type")

    now = clock_now()
    changed = 0
    for row in rows:
        if row.is_published != payload.is_published:
            row.is_published = payload.is_published
            row.published_at = now if payload.is_published else None
            row.published_by = current_user.user_id if payload.is_published else None
            changed += 1

    scope = payload.exam_type.value if payload.exam_type else "all exams"
    write_audit_log(
        db, current_user,
        "PUBLISH_RESULT" if payload.is_published else "RETRACT_RESULT",
        "Result", payload.subject_id, f"{subject.code} {scope} count={changed}", request,
    )
    db.commit()

    verb = "published" if payload.is_published else "retracted"
    return MessageResponse(
        detail=f"{changed} result(s) {verb} for {subject.code} ({scope})"
    )


@router.put("/results/{result_id}", response_model=ResultResponse,
            summary="Correct marks (Teacher+)")
def update_result(
    result_id: int,
    payload: ResultUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """
    Amend marks. Any change retracts publication so the correction must be
    re-approved by Faculty before students see it.
    """
    result = db.get(Result, result_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Result {result_id} does not exist")
    _assert_can_edit_subject(db, result.subject_id, current_user)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")

    marks = changes.get("marks", result.marks)
    max_marks = changes.get("max_marks", result.max_marks)
    if marks > max_marks:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Marks ({marks}) cannot exceed the maximum ({max_marks})")

    for field, value in changes.items():
        setattr(result, field, value)
    result.is_published = False
    result.published_at = None
    result.published_by = None

    db.commit()
    db.refresh(result)
    return _with_percentage(result)


@router.delete("/results/{result_id}", response_model=MessageResponse,
               summary="Delete a result (Teacher+)")
def delete_result(
    result_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    result = db.get(Result, result_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Result {result_id} does not exist")
    _assert_can_edit_subject(db, result.subject_id, current_user)
    db.delete(result)
    db.commit()
    return MessageResponse(detail="Result deleted")


# ═════════════════════════════════════════════════════════════════════════════
#  5. ASSIGNMENTS
# ═════════════════════════════════════════════════════════════════════════════
@router.get("/assignments", response_model=List[AssignmentResponse],
            summary="List assignments, scoped to the caller's role")
def list_assignments(
    subject_id: Optional[int] = Query(default=None, ge=1),
    upcoming_only: bool = Query(default=False, description="Hide anything already past due"),
    due_before: Optional[date_type] = None,
    limit: int = Query(default=200, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    * **Student** → assignments for the subjects they are enrolled in.
    * **Teacher** → assignments for the subjects they teach.
    * **Faculty / Admin** → everything.

    Ordered by ``due_date`` ascending, which is the order the UI feed needs.
    """
    stmt = (
        select(Assignment)
        .join(Subject, Subject.subject_id == Assignment.subject_id)
        .options(selectinload(Assignment.subject).selectinload(Subject.teacher))
    )

    if current_user.role == UserRole.STUDENT:
        profile = current_user.student_profile
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND,
                                "No student profile is linked to this account")
        stmt = stmt.where(_enrolled_subject_filter(profile))
    elif current_user.role == UserRole.TEACHER:
        stmt = stmt.where(Subject.teacher_id == current_user.user_id)
    elif current_user.role == UserRole.FACULTY:
        # Faculty should see assignments for their department (or department-agnostic subjects).
        if current_user.department:
            stmt = stmt.where(
                or_(Subject.department == current_user.department, Subject.department.is_(None))
            )

    if subject_id is not None:
        stmt = stmt.where(Assignment.subject_id == subject_id)
    if upcoming_only:
        stmt = stmt.where(Assignment.due_date >= date_type.today())
    if due_before is not None:
        stmt = stmt.where(Assignment.due_date <= due_before)

    return db.execute(
        stmt.order_by(Assignment.due_date.asc(), Assignment.created_at.desc()).limit(limit)
    ).scalars().all()


@router.get("/assignments/{assignment_id}", response_model=AssignmentResponse,
            summary="Get one assignment")
def get_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    stmt = (
        select(Assignment)
        .options(selectinload(Assignment.subject))
        .where(Assignment.assignment_id == assignment_id)
    )
    assignment = db.execute(stmt).scalar_one_or_none()
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Assignment {assignment_id} does not exist")
    return assignment


@router.post("/assignments", response_model=AssignmentResponse,
             status_code=status.HTTP_201_CREATED, summary="Post an assignment (Teacher+)")
def create_assignment(
    payload: AssignmentCreate,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    """Create an assignment against a subject the caller is allowed to write to."""
    subject = _assert_can_edit_subject(db, payload.subject_id, current_user)
    assignment = Assignment(**payload.model_dump())
    db.add(assignment)
    db.flush()
    write_audit_log(db, current_user, "CREATE", "Assignment", assignment.assignment_id,
                    f"{subject.code}: {payload.title}", request)
    db.commit()
    db.refresh(assignment)
    return assignment


@router.put("/assignments/{assignment_id}", response_model=AssignmentResponse,
            summary="Update an assignment (Teacher+)")
def update_assignment(
    assignment_id: int,
    payload: AssignmentUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Assignment {assignment_id} does not exist")
    _assert_can_edit_subject(db, assignment.subject_id, current_user)

    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields supplied to update")
    for field, value in changes.items():
        setattr(assignment, field, value)
    db.commit()
    db.refresh(assignment)
    return assignment


@router.delete("/assignments/{assignment_id}", response_model=MessageResponse,
               summary="Delete an assignment (Teacher+)")
def delete_assignment(
    assignment_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(staff_or_above),
):
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            f"Assignment {assignment_id} does not exist")
    _assert_can_edit_subject(db, assignment.subject_id, current_user)
    db.delete(assignment)
    db.commit()
    return MessageResponse(detail="Assignment deleted")
