"""
Campus Service Hub — SQLAlchemy 2.0 ORM models.

Design notes
------------
* **Declarative 2.0 syntax** — every column uses `Mapped[...]` +
  `mapped_column(...)`, which gives full static-type information to editors,
  mypy and Pydantic's `from_attributes` conversion.

* **Referential integrity** — foreign keys declare explicit `ondelete`
  behaviour:
      - ``CASCADE``  where a row is meaningless without its parent
        (a student's attendance row cannot outlive the student).
      - ``SET NULL`` where history must survive the parent
        (an audit log entry, a published notice, a created event).
  The matching `relationship(..., cascade=...)` / `passive_deletes=True` pairs
  let MySQL perform the delete instead of the ORM loading every child first.

* **Indexing for analytics** — every categorical column (`role`, `status`,
  `type`, `department`, `semester`) and every temporal column (`date`,
  `created_at`, `timestamp`, `event_date`, `due_date`) is indexed, plus
  composite indexes matching the exact filters the admin dashboard issues
  (e.g. ``(subject_id, date)`` for per-subject attendance aggregation).

* **Bidirectional relationships** — every `relationship()` declares
  `back_populates`, so both sides stay in sync in the identity map and either
  direction can be traversed or eagerly loaded.

* **One clock.** Every timestamp column carries a Python-side
  ``default=datetime.now`` *as well as* ``server_default=func.current_timestamp()``. The
  server default alone is not enough: it asks the database for the time, while
  the application compares those values against ``datetime.now()`` in its own
  process. A database container running UTC and an application container running
  a local timezone will disagree by hours, and every "within the last N minutes"
  comparison — login throttling, complaint turnaround, audit date filters —
  silently stops working. The Python default makes ORM inserts and comparisons
  use the same clock; the server default remains for rows written outside the
  ORM.
"""

from __future__ import annotations

import enum
from datetime import date as date_type
from datetime import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    JSON,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.clock import now as _clock_now
from app.database import Base


# ═════════════════════════════════════════════════════════════════════════════
#  ENUMERATIONS
# ═════════════════════════════════════════════════════════════════════════════
class UserRole(str, enum.Enum):
    """Four-level role hierarchy used by the RBAC layer."""

    STUDENT = "Student"
    TEACHER = "Teacher"
    FACULTY = "Faculty"
    ADMIN = "Admin"


class AttendanceStatus(str, enum.Enum):
    PRESENT = "Present"
    ABSENT = "Absent"


class ComplaintStatus(str, enum.Enum):
    PENDING = "Pending"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"


class ComplaintCategory(str, enum.Enum):
    ACADEMIC = "Academic"
    INFRASTRUCTURE = "Infrastructure"
    HOSTEL = "Hostel"
    CANTEEN = "Canteen"
    LIBRARY = "Library"
    ADMINISTRATION = "Administration"
    OTHER = "Other"


class ItemType(str, enum.Enum):
    LOST = "Lost"
    FOUND = "Found"


class ItemStatus(str, enum.Enum):
    OPEN = "Open"
    CLAIMED = "Claimed"
    RETURNED = "Returned"
    CLOSED = "Closed"


class DayOfWeek(str, enum.Enum):
    SUNDAY = "Sunday"
    MONDAY = "Monday"
    TUESDAY = "Tuesday"
    WEDNESDAY = "Wednesday"
    THURSDAY = "Thursday"
    FRIDAY = "Friday"
    SATURDAY = "Saturday"


class ExamType(str, enum.Enum):
    INTERNAL_1 = "Internal 1"
    INTERNAL_2 = "Internal 2"
    PRACTICAL = "Practical"
    SEMESTER = "Semester"


# Numeric privilege level per role — higher inherits the rights of lower.
ROLE_LEVEL: dict[UserRole, int] = {
    UserRole.STUDENT: 1,
    UserRole.TEACHER: 2,
    UserRole.FACULTY: 3,
    UserRole.ADMIN: 4,
}


# ═════════════════════════════════════════════════════════════════════════════
#  1. USER
# ═════════════════════════════════════════════════════════════════════════════
class User(Base):
    """Authentication principal. Every actor in the system is a User."""

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email"),
        Index("ix_users_role_active", "role", "is_active"),
        {"comment": "Authentication and role assignment for all system actors"},
    )

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # The person behind the account. A student's name also lives on their
    # StudentProfile — that is the academic record, and it is what transcripts
    # and mark sheets read from. This column is the *account* name, and it is
    # the only name staff have: a Subject points at a User, so without it a
    # timetable can only identify a lecturer by their email address.
    full_name: Mapped[Optional[str]] = mapped_column(String(120), index=True, nullable=True)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, native_enum=False, length=20),
        default=UserRole.STUDENT,
        index=True,
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    # Department a staff member oversees. NULL for students (their department
    # lives on StudentProfile) and for Admins, who are not department-scoped.
    department: Mapped[Optional[str]] = mapped_column(String(80), index=True, nullable=True)

    # Bumped whenever every existing session for this account must stop working:
    # a password change, a password reset, or an explicit "sign out everywhere".
    #
    # A JWT cannot be un-issued — that is the trade-off for statelessness. So
    # every token carries the version it was minted under, and a mismatch is
    # rejected. This turns a 7-day stolen refresh token from "valid until it
    # expires" into "valid until the owner changes their password", which is the
    # one action a victim actually takes.
    token_version: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(),
        onupdate=_clock_now, nullable=True
    )

    # ── Relationships ────────────────────────────────────────────────────────
    student_profile: Mapped[Optional["StudentProfile"]] = relationship(
        "StudentProfile",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    subjects_taught: Mapped[List["Subject"]] = relationship(
        "Subject", back_populates="teacher", passive_deletes=True
    )
    assigned_complaints: Mapped[List["Complaint"]] = relationship(
        "Complaint", back_populates="assignee", passive_deletes=True
    )
    events_created: Mapped[List["Event"]] = relationship(
        "Event", back_populates="creator", passive_deletes=True
    )
    lost_found_reports: Mapped[List["LostFoundItem"]] = relationship(
        "LostFoundItem",
        back_populates="reporter",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    notices_posted: Mapped[List["Notice"]] = relationship(
        "Notice", back_populates="author", passive_deletes=True
    )
    audit_logs: Mapped[List["AuditLog"]] = relationship(
        "AuditLog", back_populates="user", passive_deletes=True
    )
    reset_tokens: Mapped[List["PasswordResetToken"]] = relationship(
        "PasswordResetToken",
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    # ── Convenience helpers ──────────────────────────────────────────────────
    @property
    def role_level(self) -> int:
        """Numeric privilege level, used by the hierarchical RBAC check."""
        return ROLE_LEVEL[self.role]

    @property
    def display_name(self) -> str:
        """
        What a screen should call this account.

        Falls back to the email's local part rather than to the whole address,
        so an account created before names existed still reads as a person in a
        timetable instead of leaving a blank cell.
        """
        if self.full_name:
            return self.full_name
        if self.student_profile is not None:
            return self.student_profile.full_name
        return self.email.split("@", 1)[0].replace(".", " ").title()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.user_id} email={self.email!r} role={self.role.value}>"


# ═════════════════════════════════════════════════════════════════════════════
#  2. STUDENT_PROFILE
# ═════════════════════════════════════════════════════════════════════════════
class StudentProfile(Base):
    """Academic identity of a student — one-to-one with a User of role Student."""

    __tablename__ = "student_profiles"
    __table_args__ = (
        UniqueConstraint("user_id"),
        UniqueConstraint("roll_no"),
        Index("ix_student_dept_sem", "department", "semester"),
        {"comment": "Academic profile attached to a Student user"},
    )

    student_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    roll_no: Mapped[str] = mapped_column(String(30), index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    semester: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    department: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    phone: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    batch_year: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    # ── Relationships ────────────────────────────────────────────────────────
    user: Mapped["User"] = relationship("User", back_populates="student_profile")
    attendance_records: Mapped[List["Attendance"]] = relationship(
        "Attendance",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    results: Mapped[List["Result"]] = relationship(
        "Result", back_populates="student", cascade="all, delete-orphan", passive_deletes=True
    )
    complaints: Mapped[List["Complaint"]] = relationship(
        "Complaint", back_populates="student", cascade="all, delete-orphan", passive_deletes=True
    )
    event_registrations: Mapped[List["EventRegistration"]] = relationship(
        "EventRegistration",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<StudentProfile id={self.student_id} roll={self.roll_no!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  3. SUBJECT
# ═════════════════════════════════════════════════════════════════════════════
class Subject(Base):
    """A taught course, owned by a Teacher user."""

    __tablename__ = "subjects"
    __table_args__ = (
        UniqueConstraint("code"),
        Index("ix_subject_sem_dept", "semester", "department"),
        {"comment": "Courses offered, each assigned to a teacher"},
    )

    subject_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True, nullable=False)
    semester: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    department: Mapped[Optional[str]] = mapped_column(String(80), index=True, nullable=True)
    credit_hours: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    # Teacher may be unassigned or removed — keep the subject, null the link.
    teacher_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    # ── Relationships ────────────────────────────────────────────────────────
    teacher: Mapped[Optional["User"]] = relationship("User", back_populates="subjects_taught")
    schedules: Mapped[List["ClassSchedule"]] = relationship(
        "ClassSchedule",
        back_populates="subject",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    attendance_records: Mapped[List["Attendance"]] = relationship(
        "Attendance",
        back_populates="subject",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    results: Mapped[List["Result"]] = relationship(
        "Result", back_populates="subject", cascade="all, delete-orphan", passive_deletes=True
    )
    assignments: Mapped[List["Assignment"]] = relationship(
        "Assignment", back_populates="subject", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Subject id={self.subject_id} code={self.code!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  4. CLASS_SCHEDULE
# ═════════════════════════════════════════════════════════════════════════════
class ClassSchedule(Base):
    """A recurring weekly timetable slot for a subject."""

    __tablename__ = "class_schedules"
    __table_args__ = (
        UniqueConstraint("subject_id", "day_of_week", "time_slot", name="uq_schedule_slot"),
        Index("ix_schedule_day_slot", "day_of_week", "time_slot"),
        {"comment": "Weekly timetable entries"},
    )

    schedule_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.subject_id", ondelete="CASCADE"), index=True, nullable=False
    )
    day_of_week: Mapped[DayOfWeek] = mapped_column(
        SAEnum(DayOfWeek, native_enum=False, length=12), index=True, nullable=False
    )
    time_slot: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    room: Mapped[str] = mapped_column(String(40), nullable=False)

    subject: Mapped["Subject"] = relationship("Subject", back_populates="schedules")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<ClassSchedule {self.day_of_week} {self.time_slot} room={self.room!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  5. ATTENDANCE
# ═════════════════════════════════════════════════════════════════════════════
class Attendance(Base):
    """One attendance mark for one student, in one subject, on one date."""

    __tablename__ = "attendance"
    __table_args__ = (
        # A student can only be marked once per subject per day.
        UniqueConstraint("student_id", "subject_id", "date", name="uq_attendance_unique_mark"),
        # Covering indexes for the dashboard's aggregation queries.
        Index("ix_attendance_subject_date", "subject_id", "date"),
        Index("ix_attendance_student_subject", "student_id", "subject_id"),
        Index("ix_attendance_status_date", "status", "date"),
        {"comment": "Per-class attendance marks"},
    )

    attendance_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"), index=True, nullable=False
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.subject_id", ondelete="CASCADE"), index=True, nullable=False
    )
    date: Mapped[date_type] = mapped_column(Date, index=True, nullable=False)
    status: Mapped[AttendanceStatus] = mapped_column(
        SAEnum(AttendanceStatus, native_enum=False, length=10),
        default=AttendanceStatus.PRESENT,
        index=True,
        nullable=False,
    )
    marked_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    student: Mapped["StudentProfile"] = relationship(
        "StudentProfile", back_populates="attendance_records"
    )
    subject: Mapped["Subject"] = relationship("Subject", back_populates="attendance_records")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Attendance student={self.student_id} date={self.date} {self.status}>"


# ═════════════════════════════════════════════════════════════════════════════
#  6. RESULT
# ═════════════════════════════════════════════════════════════════════════════
class Result(Base):
    """Marks obtained by a student in a subject for a given exam type."""

    __tablename__ = "results"
    __table_args__ = (
        UniqueConstraint("student_id", "subject_id", "exam_type", name="uq_result_unique_entry"),
        Index("ix_result_subject_exam", "subject_id", "exam_type"),
        Index("ix_result_student_exam", "student_id", "exam_type"),
        Index("ix_results_published", "is_published"),
        Index("ix_result_published", "is_published", "created_at"),
        {"comment": "Internal and semester examination marks"},
    )

    result_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"), index=True, nullable=False
    )
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.subject_id", ondelete="CASCADE"), index=True, nullable=False
    )
    exam_type: Mapped[ExamType] = mapped_column(
        SAEnum(ExamType, native_enum=False, length=20), index=True, nullable=False
    )
    marks: Mapped[float] = mapped_column(Float, nullable=False)
    max_marks: Mapped[float] = mapped_column(Float, default=100.0, nullable=False)
    # Marks stay invisible to students until a Faculty member publishes them.
    is_published: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    published_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    student: Mapped["StudentProfile"] = relationship("StudentProfile", back_populates="results")
    subject: Mapped["Subject"] = relationship("Subject", back_populates="results")

    @property
    def percentage(self) -> float:
        """Marks expressed as a percentage of `max_marks`."""
        return round((self.marks / self.max_marks) * 100, 2) if self.max_marks else 0.0

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Result student={self.student_id} subject={self.subject_id} {self.marks}>"


# ═════════════════════════════════════════════════════════════════════════════
#  7. ASSIGNMENT
# ═════════════════════════════════════════════════════════════════════════════
class Assignment(Base):
    """A task issued to the students of a subject."""

    __tablename__ = "assignments"
    __table_args__ = (
        Index("ix_assignment_subject_due", "subject_id", "due_date"),
        {"comment": "Assignments uploaded by teachers"},
    )

    assignment_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    subject_id: Mapped[int] = mapped_column(
        ForeignKey("subjects.subject_id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    due_date: Mapped[date_type] = mapped_column(Date, index=True, nullable=False)
    file_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    subject: Mapped["Subject"] = relationship("Subject", back_populates="assignments")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Assignment id={self.assignment_id} title={self.title!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  8. COMPLAINT
# ═════════════════════════════════════════════════════════════════════════════
class Complaint(Base):
    """A grievance filed by a student, tracked through a status workflow."""

    __tablename__ = "complaints"
    __table_args__ = (
        UniqueConstraint("qr_token"),
        Index("ix_complaint_status_created", "status", "created_at"),
        Index("ix_complaint_category_status", "category", "status"),
        Index("ix_complaint_assignee_status", "assigned_to", "status"),
        {"comment": "Student complaints with QR tracking receipts"},
    )

    complaint_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"), index=True, nullable=False
    )
    # Handler may leave the institution — keep the complaint, drop the link.
    assigned_to: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True
    )
    category: Mapped[ComplaintCategory] = mapped_column(
        SAEnum(ComplaintCategory, native_enum=False, length=30),
        default=ComplaintCategory.OTHER,
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[ComplaintStatus] = mapped_column(
        SAEnum(ComplaintStatus, native_enum=False, length=20),
        default=ComplaintStatus.PENDING,
        index=True,
        nullable=False,
    )
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    resolution_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )
    updated_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(),
        onupdate=_clock_now, index=True, nullable=True
    )
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True, nullable=True)

    student: Mapped["StudentProfile"] = relationship("StudentProfile", back_populates="complaints")
    assignee: Mapped[Optional["User"]] = relationship(
        "User", back_populates="assigned_complaints"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Complaint id={self.complaint_id} status={self.status}>"


# ═════════════════════════════════════════════════════════════════════════════
#  9. EVENT
# ═════════════════════════════════════════════════════════════════════════════
class Event(Base):
    """A campus event open for student registration."""

    __tablename__ = "events"
    __table_args__ = (
        Index("ix_event_date_venue", "event_date", "venue"),
        {"comment": "Campus events with capacity-limited registration"},
    )

    event_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    event_date: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    venue: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, index=True, nullable=False)
    created_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    creator: Mapped[Optional["User"]] = relationship("User", back_populates="events_created")
    registrations: Mapped[List["EventRegistration"]] = relationship(
        "EventRegistration",
        back_populates="event",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    @property
    def seats_taken(self) -> int:
        return len(self.registrations)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Event id={self.event_id} title={self.title!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  10. EVENT_REGISTRATION
# ═════════════════════════════════════════════════════════════════════════════
class EventRegistration(Base):
    """
    A student's seat in an event, verified at the door by QR scan.

    ``seat_no`` exists to make **the database** the authority on capacity.
    Counting rows and then inserting is a check-then-act race: two concurrent
    registrations can both observe the last free seat and both succeed,
    overselling the event. Instead each registration claims an explicit seat
    number, and ``uq_registration_seat`` guarantees no two rows claim the same
    one — so a lost race surfaces as an ``IntegrityError`` the application can
    retry, rather than as an oversold event nobody notices until the door.
    """

    __tablename__ = "event_registrations"
    __table_args__ = (
        UniqueConstraint("qr_token"),
        UniqueConstraint("event_id", "student_id", name="uq_registration_unique"),
        # The capacity guarantee: one row per seat, enforced by the database.
        UniqueConstraint("event_id", "seat_no", name="uq_registration_seat"),
        Index("ix_registration_event_checked", "event_id", "checked_in"),
        {"comment": "Event registrations with QR-based check-in"},
    )

    reg_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    event_id: Mapped[int] = mapped_column(
        ForeignKey("events.event_id", ondelete="CASCADE"), index=True, nullable=False
    )
    student_id: Mapped[int] = mapped_column(
        ForeignKey("student_profiles.student_id", ondelete="CASCADE"), index=True, nullable=False
    )
    # 1-based seat index within the event; never exceeds Event.capacity.
    seat_no: Mapped[int] = mapped_column(Integer, nullable=False)
    qr_token: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    checked_in: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    checked_in_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True, nullable=True)
    registered_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    event: Mapped["Event"] = relationship("Event", back_populates="registrations")
    student: Mapped["StudentProfile"] = relationship(
        "StudentProfile", back_populates="event_registrations"
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<EventRegistration id={self.reg_id} checked_in={self.checked_in}>"


# ═════════════════════════════════════════════════════════════════════════════
#  11. LOST_FOUND_ITEM
# ═════════════════════════════════════════════════════════════════════════════
class LostFoundItem(Base):
    """A lost or found belonging reported by any campus user."""

    __tablename__ = "lost_found_items"
    __table_args__ = (
        Index("ix_lostfound_type_status", "type", "status"),
        Index("ix_lostfound_category_date", "category", "reported_date"),
        {"comment": "Lost and found listings"},
    )

    item_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reported_by: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    type: Mapped[ItemType] = mapped_column(
        SAEnum(ItemType, native_enum=False, length=10), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(150), index=True, nullable=False)
    category: Mapped[Optional[str]] = mapped_column(String(60), index=True, nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)
    image_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[ItemStatus] = mapped_column(
        SAEnum(ItemStatus, native_enum=False, length=15),
        default=ItemStatus.OPEN,
        index=True,
        nullable=False,
    )
    reported_date: Mapped[date_type] = mapped_column(Date, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    reporter: Mapped["User"] = relationship("User", back_populates="lost_found_reports")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<LostFoundItem id={self.item_id} type={self.type} status={self.status}>"


# ═════════════════════════════════════════════════════════════════════════════
#  12. NOTICE
# ═════════════════════════════════════════════════════════════════════════════
class Notice(Base):
    """A digital notice-board post, targetable by role and department."""

    __tablename__ = "notices"
    __table_args__ = (
        Index("ix_notice_target_created", "target_role", "created_at"),
        Index("ix_notice_dept_created", "target_dept", "created_at"),
        {"comment": "Role- and department-targeted notices"},
    )

    notice_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    posted_by: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True
    )
    title: Mapped[str] = mapped_column(String(200), index=True, nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    # NULL in either target column means "everyone".
    target_role: Mapped[Optional[UserRole]] = mapped_column(
        SAEnum(UserRole, native_enum=False, length=20), index=True, nullable=True
    )
    target_dept: Mapped[Optional[str]] = mapped_column(String(80), index=True, nullable=True)
    is_pinned: Mapped[bool] = mapped_column(Boolean, default=False, index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    author: Mapped[Optional["User"]] = relationship("User", back_populates="notices_posted")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Notice id={self.notice_id} title={self.title!r}>"


# ═════════════════════════════════════════════════════════════════════════════
#  15. PASSWORD_RESET_TOKEN
# ═════════════════════════════════════════════════════════════════════════════
class PasswordResetToken(Base):
    """
    A single-use, time-limited permit to set a new password.

    **The token itself is never stored.** Only a SHA-256 digest of it is, for the
    same reason passwords are hashed: a database leak would otherwise hand the
    attacker a working reset link for every pending request, and password reset
    is a complete account takeover.

    The plaintext exists exactly once, in the email that was sent. If the user
    loses it, they request another — there is no recovery path, by design.

    Rows are kept after use rather than deleted, so the audit trail can show
    that a reset happened and when. ``used_at`` is what makes a token
    single-use; a token with a timestamp there is spent.
    """

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        UniqueConstraint("token_hash"),
        # The lookup performed on every reset attempt.
        Index("ix_reset_token_hash_expiry", "token_hash", "expires_at"),
        Index("ix_reset_user_created", "user_id", "created_at"),
        {"comment": "Single-use, time-limited password reset permits"},
    )

    token_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.user_id", ondelete="CASCADE"), index=True, nullable=False
    )
    # SHA-256 hex digest — 64 characters, never the token itself.
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime, index=True, nullable=False)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime, index=True, nullable=True)
    requested_ip: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    user: Mapped["User"] = relationship("User", back_populates="reset_tokens")

    @property
    def is_spent(self) -> bool:
        """True when this permit can no longer be used, for any reason."""
        return self.used_at is not None or self.expires_at < _clock_now()

    def __repr__(self) -> str:  # pragma: no cover
        return f"<PasswordResetToken user={self.user_id} spent={self.is_spent}>"


# ═════════════════════════════════════════════════════════════════════════════
#  14. LOGIN_ATTEMPT  (brute-force protection)
# ═════════════════════════════════════════════════════════════════════════════
class LoginAttempt(Base):
    """
    One record per authentication attempt, successful or not.

    Kept in its own table rather than folded into ``audit_logs`` for two
    reasons. It is written on the hot path of every login, so it must stay
    narrow and cheaply indexed; and it is keyed by **email**, not ``user_id``,
    because the attempts worth counting are precisely the ones that did not
    match a real account.

    Rows are disposable — a retention job can delete anything older than the
    lockout window without losing anything of value.
    """

    __tablename__ = "login_attempts"
    __table_args__ = (
        # The exact lookup the throttle performs on every login.
        Index("ix_login_attempt_email_time", "email", "attempted_at"),
        # Detects one address spraying many accounts.
        Index("ix_login_attempt_ip_time", "ip_address", "attempted_at"),
        {"comment": "Authentication attempts, used to throttle brute force"},
    )

    attempt_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), index=True, nullable=True)
    successful: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("0"), index=True, nullable=False)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    attempted_at: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<LoginAttempt {self.email!r} ok={self.successful}>"


# ═════════════════════════════════════════════════════════════════════════════
#  13. AUDIT_LOG
# ═════════════════════════════════════════════════════════════════════════════
class AuditLog(Base):
    """
    Immutable trail of privileged actions.

    `user_id` is SET NULL on delete rather than CASCADE: deleting an account
    must never erase the record of what that account did.
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_entity_timestamp", "entity", "timestamp"),
        Index("ix_audit_user_timestamp", "user_id", "timestamp"),
        Index("ix_audit_action_timestamp", "action", "timestamp"),
        {"comment": "Security and administrative audit trail"},
    )

    log_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.user_id", ondelete="SET NULL"), index=True, nullable=True
    )
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    entity: Mapped[str] = mapped_column(String(60), index=True, nullable=False)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    detail: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    ip_address: Mapped[Optional[str]] = mapped_column(String(45), nullable=True)

    # ── Request context, filled by the global interceptor ────────────────────
    # Without the status code an audit trail cannot distinguish a delete that
    # succeeded from one the server rejected — which is precisely the question
    # an audit is asked. `method` and `path` make an entry reproducible.
    method: Mapped[Optional[str]] = mapped_column(String(10), index=True, nullable=True)
    path: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status_code: Mapped[Optional[int]] = mapped_column(Integer, index=True, nullable=True)
    user_agent: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    timestamp: Mapped[datetime] = mapped_column(
        DateTime, default=_clock_now, server_default=func.current_timestamp(), index=True, nullable=False
    )

    user: Mapped[Optional["User"]] = relationship("User", back_populates="audit_logs")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<AuditLog id={self.log_id} action={self.action!r} entity={self.entity!r}>"

class CmsRevision(Base):
    """Immutable snapshots. Explicit consecutive keys serialize competing edits."""
    __tablename__ = "cms_revisions"
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    state: Mapped[str] = mapped_column(String(12), index=True)
    document: Mapped[dict] = mapped_column(JSON)
    actor_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(default=_clock_now)


class AutomationJob(Base):
    """Durable actions captured alongside the campus event that scheduled them."""
    __tablename__ = "automation_jobs"
    __table_args__ = (
        UniqueConstraint("event", "entity_id", "rule_name", name="uq_cms_event_rule"),
        UniqueConstraint("minute", "slot", name="uq_cms_minute_slot"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    revision_id: Mapped[int] = mapped_column(ForeignKey("cms_revisions.id"))
    event: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int]
    rule_name: Mapped[str] = mapped_column(String(80))
    action: Mapped[str] = mapped_column(String(24))
    message: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    minute: Mapped[Optional[datetime]]
    slot: Mapped[Optional[int]]
    created_at: Mapped[datetime] = mapped_column(default=_clock_now)


class TalentEntry(Base):
    """A student's project with a private evidence statement and moderation record."""
    __tablename__ = "talent_entries"
    __table_args__ = (
        Index("ix_talent_status_id", "status", "id"),
        CheckConstraint("status IN ('pending','approved','declined','withdrawn','removed')", name="ck_talent_status"),
        CheckConstraint("featured = false OR status = 'approved'", name="ck_talent_featured"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    student_id: Mapped[int] = mapped_column(ForeignKey("student_profiles.student_id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(100))
    skill: Mapped[str] = mapped_column(String(60))
    summary: Mapped[str] = mapped_column(String(800))
    evidence: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="pending")
    featured: Mapped[bool] = mapped_column(default=False)
    feedback: Mapped[Optional[str]] = mapped_column(String(500))
    reviewer_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.user_id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(default=_clock_now)
