"""
Pydantic v2 schemas — the request/response contract of the API.

Conventions
-----------
* ``*Base``     — fields shared by create/update/response.
* ``*Create``   — what the client may send when creating.
* ``*Update``   — all fields optional, for PATCH-style partial updates.
* ``*Response`` — what the API returns; configured with
  ``from_attributes=True`` so an ORM object can be returned directly.

Security note: ``password_hash`` appears in **no** response schema, so a hash
can never leak through a route that returns a User.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models import (
    AttendanceStatus,
    ComplaintCategory,
    ComplaintStatus,
    DayOfWeek,
    ExamType,
    ItemStatus,
    ItemType,
    UserRole,
)

ORM = ConfigDict(from_attributes=True)


class CountByLabel(BaseModel):
    """Generic {label, value} pair — the shape every chart in the UI consumes."""

    label: str
    value: float


# ═════════════════════════════════════════════════════════════════════════════
#  AUTH & TOKENS
# ═════════════════════════════════════════════════════════════════════════════
class Token(BaseModel):
    """Response body of a successful login."""

    access_token: Optional[str] = None
    refresh_token: Optional[str] = Field(
        default=None,
        description="Long-lived token, used only to mint new access tokens",
    )
    token_type: str = "bearer"
    expires_in: int = Field(default=3600, description="Access token lifetime in seconds")
    refresh_expires_in: Optional[int] = Field(
        default=None, description="Refresh token lifetime in seconds"
    )
    role: Optional[UserRole] = None


class RefreshRequest(BaseModel):
    """Exchange a refresh token for a fresh access token."""

    refresh_token: Optional[str] = Field(default=None, min_length=10)


class TokenPayload(BaseModel):
    """Decoded JWT claims."""

    sub: Optional[str] = None
    role: Optional[str] = None
    exp: Optional[int] = None
    type: Optional[str] = None


class LoginRequest(BaseModel):
    """Credentials submitted to `POST /auth/login`."""

    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    """Ask for a reset link. Always answered identically, existing account or not."""

    email: EmailStr


class ResetPasswordRequest(BaseModel):
    """Redeem a reset permit for a new password."""

    token: str = Field(min_length=20, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        """Same rule as registration — a reset must not be a way to weaken a password."""
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


# ═════════════════════════════════════════════════════════════════════════════
#  USER
# ═════════════════════════════════════════════════════════════════════════════
class UserBase(BaseModel):
    email: EmailStr
    role: UserRole = UserRole.STUDENT
    # Department a staff member oversees; NULL for students and admins.
    department: Optional[str] = Field(default=None, max_length=80)
    # The person behind the account. For staff this is the only name there is.
    full_name: Optional[str] = Field(default=None, max_length=120)


class UserCreate(UserBase):
    """
    Admin-facing user creation payload — accepts a role.

    Used only by ``POST /users``, which is gated to Admin callers. It must
    never back a publicly reachable endpoint: accepting ``role`` from an
    unauthenticated or self-service caller is a privilege-escalation hole.
    """

    password: str = Field(min_length=8, max_length=128)

    # Optional student-profile fields — supplied when role is Student so that
    # registration creates the User and the StudentProfile in one transaction.
    full_name: Optional[str] = Field(default=None, max_length=120)
    roll_no: Optional[str] = Field(default=None, max_length=30)
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    department: Optional[str] = Field(default=None, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        """Reject passwords that are trivially weak."""
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class UserRegisterRequest(BaseModel):
    """
    Public self-registration payload — ``POST /auth/register``.

    Deliberately carries **no** ``role`` field. Every account created through
    this endpoint is a Student; staff and admin accounts are provisioned by an
    administrator via ``POST /users``. Accepting a client-supplied role here
    previously let anyone register themselves as Admin.
    """

    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: Optional[str] = Field(default=None, max_length=120)
    roll_no: Optional[str] = Field(default=None, max_length=30)
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    department: Optional[str] = Field(default=None, max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)

    @field_validator("password")
    @classmethod
    def password_strength(cls, v: str) -> str:
        """Reject passwords that are trivially weak."""
        if not any(c.isalpha() for c in v) or not any(c.isdigit() for c in v):
            raise ValueError("Password must contain at least one letter and one digit")
        return v


class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None
    department: Optional[str] = None
    full_name: Optional[str] = Field(default=None, max_length=120)


class UserResponse(UserBase):
    """Public representation of a user — never includes the password hash."""

    model_config = ORM

    user_id: int
    is_active: bool
    created_at: datetime


# ═════════════════════════════════════════════════════════════════════════════
#  STUDENT PROFILE
# ═════════════════════════════════════════════════════════════════════════════
class StudentProfileBase(BaseModel):
    roll_no: str = Field(max_length=30)
    full_name: str = Field(max_length=120)
    semester: int = Field(ge=1, le=8)
    department: str = Field(max_length=80)
    phone: Optional[str] = Field(default=None, max_length=20)
    batch_year: Optional[int] = None


class StudentProfileCreate(StudentProfileBase):
    user_id: int


class StudentProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    department: Optional[str] = None
    phone: Optional[str] = None
    batch_year: Optional[int] = None


class StudentProfileResponse(StudentProfileBase):
    model_config = ORM

    student_id: int
    user_id: int
    created_at: datetime


class StudentProfileDetail(StudentProfileResponse):
    """Profile plus the linked account, for the "my profile" screen."""

    user: Optional[UserResponse] = None


class UserWithProfile(UserResponse):
    student_profile: Optional[StudentProfileResponse] = None


# ═════════════════════════════════════════════════════════════════════════════
#  SUBJECT & SCHEDULE
# ═════════════════════════════════════════════════════════════════════════════
class SubjectBase(BaseModel):
    name: str = Field(max_length=120)
    code: str = Field(max_length=30)
    semester: int = Field(ge=1, le=8)
    department: Optional[str] = None
    # The ceiling has to clear a full-year nursing practical, not a lecture
    # course: B.Sc.Nursing "Medical Surgical & Geriatric Nursing (P)" carries 22
    # credits in the published curriculum. A cap of 10 was rejecting real rows
    # on the way *out*, turning every subject and result listing into a 500.
    credit_hours: Optional[int] = Field(default=3, ge=1, le=30)
    teacher_id: Optional[int] = None


class SubjectCreate(SubjectBase):
    pass


class SubjectUpdate(BaseModel):
    name: Optional[str] = None
    code: Optional[str] = None
    semester: Optional[int] = Field(default=None, ge=1, le=8)
    department: Optional[str] = None
    credit_hours: Optional[int] = Field(default=None, ge=1, le=30)
    teacher_id: Optional[int] = None


class SubjectResponse(SubjectBase):
    model_config = ORM

    subject_id: int
    created_at: datetime
    teacher: Optional[UserResponse] = None


class ClassScheduleBase(BaseModel):
    subject_id: int
    day_of_week: DayOfWeek
    time_slot: str = Field(max_length=40, examples=["10:00 - 11:00"])
    # Room can be omitted on create: the server will auto-assign a canonical
    # room per (department, semester) if one exists or create one deterministically.
    room: Optional[str] = Field(default=None, max_length=40)


class ClassScheduleCreate(ClassScheduleBase):
    pass


class ClassScheduleUpdate(BaseModel):
    day_of_week: Optional[DayOfWeek] = None
    time_slot: Optional[str] = None
    room: Optional[str] = None


class ClassScheduleResponse(ClassScheduleBase):
    model_config = ORM

    schedule_id: int
    subject: Optional[SubjectResponse] = None


# ═════════════════════════════════════════════════════════════════════════════
#  ATTENDANCE
# ═════════════════════════════════════════════════════════════════════════════
class AttendanceBase(BaseModel):
    student_id: int
    subject_id: int
    date: date
    status: AttendanceStatus = AttendanceStatus.PRESENT


class AttendanceCreate(AttendanceBase):
    pass


class AttendanceMarkItem(BaseModel):
    """One row inside a bulk attendance submission."""

    student_id: int
    status: AttendanceStatus


class AttendanceBulkCreate(BaseModel):
    """Payload a teacher submits to mark a whole class at once."""

    subject_id: int
    date: date
    records: List[AttendanceMarkItem]


class AttendanceUpdate(BaseModel):
    status: AttendanceStatus


class AttendanceResponse(AttendanceBase):
    model_config = ORM

    attendance_id: int
    created_at: datetime
    subject: Optional[SubjectResponse] = None


# ── Timeseries structures for frontend charting ──────────────────────────────
class AttendanceDayPoint(BaseModel):
    """One point on the date axis: how many classes were held and attended."""

    date: date
    present: int
    absent: int
    total: int
    percentage: float


class AttendanceMonthPoint(BaseModel):
    """One point on the month axis, for the semester trend line."""

    period: str = Field(examples=["2026-07"])
    present: int
    absent: int
    total: int
    percentage: float


class SubjectAttendanceSeries(BaseModel):
    """A per-subject categorical series with its own date axis."""

    subject_id: int
    subject_code: str
    subject_name: str
    total_classes: int
    attended: int
    absent: int
    percentage: float
    below_threshold: bool
    can_miss: int = 0
    must_attend: int = 0
    note: str = ""
    points: List[AttendanceDayPoint]


class AttendanceTimeseries(BaseModel):
    """
    Attendance shaped for direct consumption by Chart.js.

    * `by_date`     — one point per date across all subjects (line chart)
    * `by_month`    — semester trend (line chart)
    * `by_subject`  — categorical breakdown, each with its own series (bar chart)
    * `status_split`— Present/Absent totals (doughnut chart)
    """

    student_id: int
    roll_no: str
    full_name: str
    semester: int
    department: str
    threshold: int
    date_from: Optional[date] = None
    date_to: Optional[date] = None
    total_classes: int
    total_present: int
    total_absent: int
    overall_percentage: float
    eligible: bool
    by_date: List[AttendanceDayPoint]
    by_month: List[AttendanceMonthPoint]
    by_subject: List[SubjectAttendanceSeries]
    status_split: List[CountByLabel]


# ── Aggregated academic performance ──────────────────────────────────────────
class ExamBreakdown(BaseModel):
    exam_type: ExamType
    marks: float
    max_marks: float
    percentage: float


class SubjectPerformance(BaseModel):
    subject_id: int
    subject_code: str
    subject_name: str
    credit_hours: Optional[int] = None
    obtained: float
    total: float
    percentage: float
    grade: str
    exams: List[ExamBreakdown]


class SemesterPerformance(BaseModel):
    """Aggregated semester report for one student."""

    student_id: int
    roll_no: str
    full_name: str
    semester: int
    department: str
    subjects_graded: int
    total_obtained: float
    total_max: float
    overall_percentage: float
    overall_grade: str
    best_subject: Optional[str] = None
    weakest_subject: Optional[str] = None
    pending_publication: int = Field(
        default=0, description="Entered but unpublished results (staff view only)"
    )
    by_subject: List[SubjectPerformance]
    by_exam_type: List[CountByLabel]


class AttendanceSummary(BaseModel):
    """Per-subject attendance percentage for a single student."""

    subject_id: int
    subject_name: str
    subject_code: str
    total_classes: int
    attended: int
    percentage: float
    below_threshold: bool
    # Actionable figures: a percentage says where you stand, these say what to do.
    can_miss: int = Field(default=0, description="Further classes missable while staying eligible")
    must_attend: int = Field(default=0, description="Consecutive classes needed to recover")
    note: str = Field(default="", description="One plain sentence a student can act on")


# ═════════════════════════════════════════════════════════════════════════════
#  RESULT
# ═════════════════════════════════════════════════════════════════════════════
class ResultBase(BaseModel):
    student_id: int
    subject_id: int
    exam_type: ExamType
    marks: float = Field(ge=0)
    max_marks: float = Field(default=100, gt=0)


class ResultCreate(ResultBase):
    pass


class ResultUpdate(BaseModel):
    marks: Optional[float] = Field(default=None, ge=0)
    max_marks: Optional[float] = Field(default=None, gt=0)


class ResultPublishRequest(BaseModel):
    """Faculty-only toggle that makes marks visible to students."""

    is_published: bool = True
    subject_id: Optional[int] = Field(
        default=None, description="Publish every result for this subject"
    )
    exam_type: Optional[ExamType] = Field(
        default=None, description="Narrow the bulk publish to one exam type"
    )


class ResultResponse(ResultBase):
    model_config = ORM

    result_id: int
    is_published: bool
    published_at: Optional[datetime] = None
    created_at: datetime
    percentage: float = 0.0
    subject: Optional[SubjectResponse] = None


# ═════════════════════════════════════════════════════════════════════════════
#  ASSIGNMENT
# ═════════════════════════════════════════════════════════════════════════════
class AssignmentBase(BaseModel):
    subject_id: int
    title: str = Field(max_length=200)
    description: Optional[str] = None
    due_date: date
    file_url: Optional[str] = None


class AssignmentCreate(AssignmentBase):
    pass


class AssignmentUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    due_date: Optional[date] = None
    file_url: Optional[str] = None


class AssignmentResponse(AssignmentBase):
    model_config = ORM

    assignment_id: int
    created_at: datetime
    subject: Optional[SubjectResponse] = None


# ═════════════════════════════════════════════════════════════════════════════
#  COMPLAINT
# ═════════════════════════════════════════════════════════════════════════════
class ComplaintBase(BaseModel):
    category: ComplaintCategory = ComplaintCategory.OTHER
    title: str = Field(max_length=200)
    description: str = Field(min_length=5)


class ComplaintCreate(ComplaintBase):
    pass


class ComplaintUpdate(BaseModel):
    status: Optional[ComplaintStatus] = None
    assigned_to: Optional[int] = None
    resolution_note: Optional[str] = None
    category: Optional[ComplaintCategory] = None


class ComplaintResponse(ComplaintBase):
    model_config = ORM

    complaint_id: int
    student_id: int
    assigned_to: Optional[int] = None
    status: ComplaintStatus
    qr_token: str
    resolution_note: Optional[str] = None
    created_at: datetime
    updated_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    student: Optional[StudentProfileResponse] = None
    assignee: Optional[UserResponse] = None


class ComplaintStatusUpdate(BaseModel):
    """Payload for the dedicated status-transition endpoint."""

    status: ComplaintStatus
    resolution_note: Optional[str] = Field(
        default=None, description="Required when moving to Resolved"
    )
    assigned_to: Optional[int] = Field(
        default=None, description="Optionally (re)assign while changing status"
    )


class ComplaintHistoryEntry(BaseModel):
    """One dated event in a complaint's life."""

    at: datetime
    event: str
    actor: Optional[str] = None
    detail: Optional[str] = None


class ComplaintHistory(BaseModel):
    """Full timestamp audit trail for a single complaint."""

    complaint_id: int
    qr_token: str
    current_status: ComplaintStatus
    created_at: datetime
    updated_at: Optional[datetime] = None
    resolved_at: Optional[datetime] = None
    turnaround_hours: Optional[float] = Field(
        default=None, description="Hours from filing to resolution"
    )
    entries: List[ComplaintHistoryEntry]


class ComplaintReceipt(BaseModel):
    """Returned right after filing — includes the QR image as a data URI."""

    complaint_id: int
    qr_token: str
    qr_image: str
    status: ComplaintStatus
    created_at: datetime


# ═════════════════════════════════════════════════════════════════════════════
#  EVENT & REGISTRATION
# ═════════════════════════════════════════════════════════════════════════════
class EventBase(BaseModel):
    title: str = Field(max_length=200)
    description: Optional[str] = None
    event_date: datetime
    venue: str = Field(max_length=120)
    capacity: int = Field(default=100, ge=1)


class EventCreate(EventBase):
    pass


class EventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    event_date: Optional[datetime] = None
    venue: Optional[str] = None
    capacity: Optional[int] = Field(default=None, ge=1)
    is_open: Optional[bool] = None


class EventResponse(EventBase):
    model_config = ORM

    event_id: int
    is_open: bool
    created_by: Optional[int] = None
    created_at: datetime
    # Computed by the router, not stored on the row.
    seats_taken: int = 0
    seats_left: int = 0
    fill_percentage: float = 0.0
    checked_in_count: int = 0
    is_full: bool = False
    is_past: bool = False
    registration_open: bool = Field(
        default=True,
        description="is_open AND not full AND the event has not started",
    )
    # Caller-specific — only meaningful for a Student.
    is_registered: bool = False
    my_reg_id: Optional[int] = None
    my_checked_in: bool = False


class EventRegistrationResponse(BaseModel):
    model_config = ORM

    reg_id: int
    event_id: int
    student_id: int
    seat_no: Optional[int] = None
    qr_token: str
    checked_in: bool
    checked_in_at: Optional[datetime] = None
    registered_at: datetime
    event: Optional[EventResponse] = None
    student: Optional[StudentProfileResponse] = None


class EventTicket(BaseModel):
    """
    Registration confirmation carrying the scannable QR code.

    Contains everything the printable "Admit One" ticket renders, so the
    frontend needs no second lookup after registering.
    """

    reg_id: int
    event_id: int
    event_title: str
    event_date: datetime
    venue: str
    qr_token: str
    qr_image: str
    checked_in: bool = False
    seat_no: Optional[int] = None
    student_name: Optional[str] = None
    roll_no: Optional[str] = None
    registered_at: Optional[datetime] = None


class EventCheckInRequest(BaseModel):
    """A scanned (or hand-typed) event ticket token."""

    qr_token: str = Field(min_length=4, max_length=64)


class EventCheckInResponse(BaseModel):
    """
    Outcome of a door scan.

    `reason` is a stable machine-readable code so the UI can pick its colour and
    wording without string-matching the human message:

    ``approved``       first valid scan — the attendee was just admitted
    ``already_used``   this ticket has already been scanned (reuse blocked)
    ``unknown_token``  no registration matches the token
    ``registration_closed`` the event was cancelled after this ticket was issued
    """

    valid: bool
    reason: str
    message: str
    reg_id: Optional[int] = None
    student_name: Optional[str] = None
    roll_no: Optional[str] = None
    department: Optional[str] = None
    event_id: Optional[int] = None
    event_title: Optional[str] = None
    event_venue: Optional[str] = None
    checked_in_at: Optional[datetime] = None
    # Live door counters, so the scanner UI updates without a second request.
    checked_in_count: Optional[int] = None
    seats_taken: Optional[int] = None
    capacity: Optional[int] = None


class CheckInLogEntry(BaseModel):
    """One line of the door log for an event."""

    at: datetime
    roll_no: Optional[str] = None
    student_name: Optional[str] = None
    action: str


class EventStats(BaseModel):
    """Organizer dashboard figures for a single event."""

    event_id: int
    title: str
    venue: str
    event_date: datetime
    capacity: int
    seats_taken: int
    seats_left: int
    fill_percentage: float
    checked_in_count: int
    not_arrived_count: int
    attendance_rate: float
    is_open: bool
    is_past: bool
    registrations_by_department: List[CountByLabel]
    registrations_by_semester: List[CountByLabel]


class QRVerifyRequest(BaseModel):
    qr_token: str = Field(max_length=64)


class QRVerifyResponse(BaseModel):
    valid: bool
    message: str
    student_name: Optional[str] = None
    roll_no: Optional[str] = None
    event_title: Optional[str] = None
    checked_in_at: Optional[datetime] = None


# ═════════════════════════════════════════════════════════════════════════════
#  LOST & FOUND
# ═════════════════════════════════════════════════════════════════════════════
class LostFoundBase(BaseModel):
    type: ItemType
    title: str = Field(max_length=150)
    category: Optional[str] = Field(default=None, max_length=60)
    description: str
    location: Optional[str] = None
    image_url: Optional[str] = None
    reported_date: date


class LostFoundCreate(LostFoundBase):
    pass


class LostFoundUpdate(BaseModel):
    title: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    location: Optional[str] = None
    image_url: Optional[str] = None
    status: Optional[ItemStatus] = None


class MatchSuggestion(BaseModel):
    """A candidate match, with the heuristic's confidence attached."""

    model_config = ORM

    item_id: int
    type: ItemType
    title: str
    category: Optional[str] = None
    description: str
    location: Optional[str] = None
    image_url: Optional[str] = None
    reported_date: date
    reporter_email: Optional[str] = None
    match_score: float = Field(description="Plausibility 0-100; a hint, not a verdict")
    days_apart: int


class LostFoundResponse(LostFoundBase):
    model_config = ORM

    item_id: int
    reported_by: int
    status: ItemStatus
    created_at: datetime
    reporter: Optional[UserResponse] = None


class LostFoundCreateResponse(BaseModel):
    """
    Result of posting a listing.

    Carries the stored item plus any potential matches found immediately, so a
    student who reports a found phone sees the matching loss report in the same
    response rather than having to go looking for it.
    """

    item: LostFoundResponse
    match_count: int = 0
    match_window_days: int = 14
    suggested_matches: List[MatchSuggestion] = Field(default_factory=list)
    message: str


# ═════════════════════════════════════════════════════════════════════════════
#  NOTICE
# ═════════════════════════════════════════════════════════════════════════════
class NoticeBase(BaseModel):
    title: str = Field(max_length=200)
    body: str
    target_role: Optional[UserRole] = None
    target_dept: Optional[str] = None
    is_pinned: bool = False


class NoticeCreate(NoticeBase):
    pass


class NoticeUpdate(BaseModel):
    title: Optional[str] = None
    body: Optional[str] = None
    target_role: Optional[UserRole] = None
    target_dept: Optional[str] = None
    is_pinned: Optional[bool] = None


class NoticeResponse(NoticeBase):
    model_config = ORM

    notice_id: int
    posted_by: Optional[int] = None
    created_at: datetime
    author: Optional[UserResponse] = None


# ═════════════════════════════════════════════════════════════════════════════
#  AUDIT LOG
# ═════════════════════════════════════════════════════════════════════════════
class AuditLogResponse(BaseModel):
    model_config = ORM

    log_id: int
    user_id: Optional[int] = None
    action: str
    entity: str
    entity_id: Optional[int] = None
    detail: Optional[str] = None
    ip_address: Optional[str] = None
    method: Optional[str] = None
    path: Optional[str] = None
    status_code: Optional[int] = None
    timestamp: datetime
    user: Optional[UserResponse] = None


class AuditLogPage(BaseModel):
    """
    A page of audit entries.

    `total` is a separate COUNT so the client can render "showing 51-100 of 4823"
    and size its pagination controls — a page of rows alone cannot tell you how
    many more there are.
    """

    total: int
    limit: int
    offset: int
    returned: int
    has_more: bool
    items: List[AuditLogResponse]


class AuditStats(BaseModel):
    """Headline counts for the audit dashboard."""

    total_entries: int
    entries_today: int
    entries_last_7_days: int
    distinct_actors: int
    failed_actions: int = Field(description="Entries with a 4xx or 5xx status")
    by_action: List[CountByLabel]
    by_entity: List[CountByLabel]
    by_status_class: List[CountByLabel]


# ═════════════════════════════════════════════════════════════════════════════
#  ANALYTICS / DASHBOARD
# ═════════════════════════════════════════════════════════════════════════════
# ── 1. Attendance trends (timeseries, grouped by date and subject) ───────────
class AttendanceTrendPoint(BaseModel):
    """One day on the trend axis."""

    date: date
    present: int
    absent: int
    total: int
    present_percentage: float
    absent_percentage: float


class SubjectTrendSeries(BaseModel):
    """A per-subject line, sharing the response's common date axis."""

    subject_id: int
    subject_code: str
    subject_name: str
    total: int
    present: int
    absent: int
    present_percentage: float
    points: List[AttendanceTrendPoint]


class AttendanceTrendResponse(BaseModel):
    """
    Attendance over a rolling window, pre-shaped for a Chart.js line chart.

    `labels` is the shared x-axis; `overall` and every entry in `by_subject`
    align to it index-for-index, so the frontend can drop them straight into
    datasets without reindexing.
    """

    days: int
    date_from: date
    date_to: date
    total_records: int
    total_present: int
    total_absent: int
    present_percentage: float
    absent_percentage: float
    labels: List[str]
    overall: List[AttendanceTrendPoint]
    by_subject: List[SubjectTrendSeries]


# ── 2. Complaint resolution ──────────────────────────────────────────────────
class ComplaintStatusCount(BaseModel):
    status: ComplaintStatus
    count: int
    percentage: float


class ComplaintResolutionResponse(BaseModel):
    """Counts by status, plus the averages an administrator actually asks about."""

    total: int
    pending: int
    in_progress: int
    resolved: int
    resolution_rate: float
    avg_resolution_hours: Optional[float] = Field(
        default=None, description="SQL AVG over resolved tickets only"
    )
    oldest_unresolved_days: Optional[int] = None
    by_status: List[ComplaintStatusCount]
    by_category: List[CountByLabel]
    labels: List[str]
    counts: List[float]


# ── 3. Event participation ───────────────────────────────────────────────────
class EventParticipationRow(BaseModel):
    event_id: int
    title: str
    event_date: datetime
    capacity: int
    registrations: int
    checked_in: int
    no_show: int
    fill_rate: float
    attendance_rate: float


class EventParticipationResponse(BaseModel):
    """Registrations against actual turnout, per event and in aggregate."""

    total_events: int
    total_capacity: int
    total_registrations: int
    total_checked_in: int
    total_no_show: int
    overall_fill_rate: float
    overall_attendance_rate: float
    labels: List[str]
    registrations_series: List[float]
    checked_in_series: List[float]
    by_event: List[EventParticipationRow]


class SystemSummary(BaseModel):
    """Headline totals shared by the dashboard and the PDF report."""

    generated_at: datetime
    total_users: int
    total_students: int
    total_teachers: int
    total_faculty: int
    total_admins: int
    active_users: int
    inactive_users: int
    total_subjects: int
    total_assignments: int
    total_complaints: int
    unresolved_complaints: int
    resolved_complaints: int
    average_attendance: float
    attendance_records: int
    total_events: int
    total_registrations: int
    total_checked_in: int
    lost_found_open: int
    lost_found_returned: int
    published_results: int
    pending_results: int


class AdminDashboard(BaseModel):
    total_users: int
    total_students: int
    total_teachers: int
    total_subjects: int
    total_events: int
    open_complaints: int
    resolved_complaints: int
    lost_found_open: int
    complaints_by_status: List[CountByLabel]
    complaints_by_category: List[CountByLabel]
    attendance_by_subject: List[CountByLabel]
    event_participation: List[CountByLabel]
    registrations_trend: List[CountByLabel]


class StudentDashboard(BaseModel):
    full_name: str
    roll_no: str
    semester: int
    department: str
    overall_attendance: float
    subjects_below_threshold: int
    pending_assignments: int
    open_complaints: int
    upcoming_events: int
    attendance_by_subject: List[CountByLabel]
    marks_by_subject: List[CountByLabel]


class TeacherDashboard(BaseModel):
    total_subjects: int
    total_students: int
    assignments_posted: int
    classes_marked_today: int
    attendance_by_subject: List[CountByLabel]


class MessageResponse(BaseModel):
    """Generic ack for endpoints with no richer payload."""

    detail: str
