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
  ``default=datetime.now`` *as well as* ``server_default=func.now()``. The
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
