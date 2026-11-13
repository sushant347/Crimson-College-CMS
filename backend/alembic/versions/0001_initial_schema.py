"""Initial schema — the thirteen core entities.

Why this file is written out longhand
-------------------------------------
It previously called ``Base.metadata.create_all()``, which was wrong in a way
that only shows up when the chain is run from scratch: ``create_all`` builds
whatever the models look like **today**, not what they looked like at revision
0001. So this migration created a table already containing ``is_published``,
and 0002 then failed trying to rename ``published`` — a column that had never
existed.

A migration is a frozen snapshot of one moment in the schema's history. It must
never read the live models, or the chain stops being reproducible and every
later revision is applied against the wrong starting point.

Everything below is therefore spelled out explicitly, exactly as the schema
stood at this revision. Later revisions add to it:

* 0002 — renames ``results.published`` to ``is_published``, adds
  ``published_at`` / ``published_by`` and ``users.department``
* 0003 — adds ``event_registrations.seat_no``
* 0004 — adds request context to ``audit_logs``
* 0005 — adds the ``login_attempts`` table

Revision ID: 0001
Revises:
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Enums are stored as VARCHAR with a CHECK-free application-level constraint
# (``native_enum=False`` on the models), so adding a value later needs no DDL.
ROLE = sa.String(length=20)
DAY = sa.String(length=12)
ATTENDANCE_STATUS = sa.String(length=10)
EXAM_TYPE = sa.String(length=20)
COMPLAINT_CATEGORY = sa.String(length=30)
COMPLAINT_STATUS = sa.String(length=20)
ITEM_TYPE = sa.String(length=10)
ITEM_STATUS = sa.String(length=15)

NOW = sa.func.now()


def upgrade() -> None:
    # ── 1. users ─────────────────────────────────────────────────────────────
    op.create_table(
        "users",
        sa.Column("user_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", ROLE, nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=True),
        sa.PrimaryKeyConstraint("user_id"),
        sa.UniqueConstraint("email"),
        comment="Authentication and role assignment for all system actors",
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_role", "users", ["role"])
    op.create_index("ix_users_is_active", "users", ["is_active"])
    op.create_index("ix_users_created_at", "users", ["created_at"])
    op.create_index("ix_users_role_active", "users", ["role", "is_active"])

    # ── 2. student_profiles ──────────────────────────────────────────────────
    op.create_table(
        "student_profiles",
        sa.Column("student_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("roll_no", sa.String(length=30), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("department", sa.String(length=80), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("batch_year", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("student_id"),
        sa.UniqueConstraint("user_id"),
        sa.UniqueConstraint("roll_no"),
        comment="Academic profile attached to a Student user",
    )
    op.create_index("ix_student_profiles_user_id", "student_profiles", ["user_id"])
    op.create_index("ix_student_profiles_roll_no", "student_profiles", ["roll_no"])
    op.create_index("ix_student_profiles_full_name", "student_profiles", ["full_name"])
    op.create_index("ix_student_profiles_semester", "student_profiles", ["semester"])
    op.create_index("ix_student_profiles_department", "student_profiles", ["department"])
    op.create_index("ix_student_profiles_batch_year", "student_profiles", ["batch_year"])
    op.create_index("ix_student_profiles_created_at", "student_profiles", ["created_at"])
    op.create_index("ix_student_dept_sem", "student_profiles", ["department", "semester"])

    # ── 3. subjects ──────────────────────────────────────────────────────────
    op.create_table(
        "subjects",
        sa.Column("subject_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("semester", sa.Integer(), nullable=False),
        sa.Column("department", sa.String(length=80), nullable=True),
        sa.Column("credit_hours", sa.Integer(), nullable=True),
        sa.Column("teacher_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["teacher_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("subject_id"),
        sa.UniqueConstraint("code"),
        comment="Courses offered, each assigned to a teacher",
    )
    op.create_index("ix_subjects_name", "subjects", ["name"])
    op.create_index("ix_subjects_code", "subjects", ["code"], unique=True)
    op.create_index("ix_subjects_semester", "subjects", ["semester"])
    op.create_index("ix_subjects_department", "subjects", ["department"])
    op.create_index("ix_subjects_teacher_id", "subjects", ["teacher_id"])
    op.create_index("ix_subjects_created_at", "subjects", ["created_at"])
    op.create_index("ix_subject_sem_dept", "subjects", ["semester", "department"])

    # ── 4. class_schedules ───────────────────────────────────────────────────
    op.create_table(
        "class_schedules",
        sa.Column("schedule_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("day_of_week", DAY, nullable=False),
        sa.Column("time_slot", sa.String(length=40), nullable=False),
        sa.Column("room", sa.String(length=40), nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.subject_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("schedule_id"),
        sa.UniqueConstraint("subject_id", "day_of_week", "time_slot",
                            name="uq_schedule_slot"),
        comment="Weekly timetable entries",
    )
    op.create_index("ix_class_schedules_subject_id", "class_schedules", ["subject_id"])
    op.create_index("ix_class_schedules_day_of_week", "class_schedules", ["day_of_week"])
    op.create_index("ix_class_schedules_time_slot", "class_schedules", ["time_slot"])
    op.create_index("ix_schedule_day_slot", "class_schedules", ["day_of_week", "time_slot"])

    # ── 5. attendance ────────────────────────────────────────────────────────
    op.create_table(
        "attendance",
        sa.Column("attendance_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("date", sa.Date(), nullable=False),
        sa.Column("status", ATTENDANCE_STATUS, nullable=False),
        sa.Column("marked_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.student_id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.subject_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["marked_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("attendance_id"),
        sa.UniqueConstraint("student_id", "subject_id", "date",
                            name="uq_attendance_unique_mark"),
        comment="Per-class attendance marks",
    )
    op.create_index("ix_attendance_student_id", "attendance", ["student_id"])
    op.create_index("ix_attendance_subject_id", "attendance", ["subject_id"])
    op.create_index("ix_attendance_date", "attendance", ["date"])
    op.create_index("ix_attendance_status", "attendance", ["status"])
    op.create_index("ix_attendance_created_at", "attendance", ["created_at"])
    op.create_index("ix_attendance_subject_date", "attendance", ["subject_id", "date"])
    op.create_index("ix_attendance_student_subject", "attendance",
                    ["student_id", "subject_id"])
    op.create_index("ix_attendance_status_date", "attendance", ["status", "date"])

    # ── 6. results ───────────────────────────────────────────────────────────
    # NOTE: `published`, not `is_published`. 0002 performs that rename, and it
    # can only work if this column is created under its original name.
    op.create_table(
        "results",
        sa.Column("result_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("exam_type", EXAM_TYPE, nullable=False),
        sa.Column("marks", sa.Float(), nullable=False),
        sa.Column("max_marks", sa.Float(), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.student_id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.subject_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("result_id"),
        sa.UniqueConstraint("student_id", "subject_id", "exam_type",
                            name="uq_result_unique_entry"),
        comment="Internal and semester examination marks",
    )
    op.create_index("ix_results_student_id", "results", ["student_id"])
    op.create_index("ix_results_subject_id", "results", ["subject_id"])
    op.create_index("ix_results_exam_type", "results", ["exam_type"])
    op.create_index("ix_results_published", "results", ["published"])
    op.create_index("ix_results_created_at", "results", ["created_at"])
    op.create_index("ix_result_subject_exam", "results", ["subject_id", "exam_type"])
    op.create_index("ix_result_student_exam", "results", ["student_id", "exam_type"])

    # ── 7. assignments ───────────────────────────────────────────────────────
    op.create_table(
        "assignments",
        sa.Column("assignment_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("subject_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("file_url", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.subject_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("assignment_id"),
        comment="Assignments uploaded by teachers",
    )
    op.create_index("ix_assignments_subject_id", "assignments", ["subject_id"])
    op.create_index("ix_assignments_due_date", "assignments", ["due_date"])
    op.create_index("ix_assignments_created_at", "assignments", ["created_at"])
    op.create_index("ix_assignment_subject_due", "assignments", ["subject_id", "due_date"])

    # ── 8. complaints ────────────────────────────────────────────────────────
    op.create_table(
        "complaints",
        sa.Column("complaint_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("assigned_to", sa.Integer(), nullable=True),
        sa.Column("category", COMPLAINT_CATEGORY, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", COMPLAINT_STATUS, nullable=False),
        sa.Column("qr_token", sa.String(length=64), nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=NOW, nullable=True),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.student_id"],
                                ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["assigned_to"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("complaint_id"),
        sa.UniqueConstraint("qr_token"),
        comment="Student complaints with QR tracking receipts",
    )
    op.create_index("ix_complaints_student_id", "complaints", ["student_id"])
    op.create_index("ix_complaints_assigned_to", "complaints", ["assigned_to"])
    op.create_index("ix_complaints_category", "complaints", ["category"])
    op.create_index("ix_complaints_status", "complaints", ["status"])
    op.create_index("ix_complaints_qr_token", "complaints", ["qr_token"], unique=True)
    op.create_index("ix_complaints_created_at", "complaints", ["created_at"])
    op.create_index("ix_complaints_updated_at", "complaints", ["updated_at"])
    op.create_index("ix_complaints_resolved_at", "complaints", ["resolved_at"])
    op.create_index("ix_complaint_status_created", "complaints", ["status", "created_at"])
    op.create_index("ix_complaint_category_status", "complaints", ["category", "status"])
    op.create_index("ix_complaint_assignee_status", "complaints", ["assigned_to", "status"])

    # ── 9. events ────────────────────────────────────────────────────────────
    op.create_table(
        "events",
        sa.Column("event_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("event_date", sa.DateTime(), nullable=False),
        sa.Column("venue", sa.String(length=120), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("is_open", sa.Boolean(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("event_id"),
        comment="Campus events with capacity-limited registration",
    )
    op.create_index("ix_events_title", "events", ["title"])
    op.create_index("ix_events_event_date", "events", ["event_date"])
    op.create_index("ix_events_venue", "events", ["venue"])
    op.create_index("ix_events_is_open", "events", ["is_open"])
    op.create_index("ix_events_created_by", "events", ["created_by"])
    op.create_index("ix_events_created_at", "events", ["created_at"])
    op.create_index("ix_event_date_venue", "events", ["event_date", "venue"])

    # ── 10. event_registrations ──────────────────────────────────────────────
    # NOTE: no `seat_no` here — 0003 adds it, along with the unique constraint
    # that is what actually enforces event capacity.
    op.create_table(
        "event_registrations",
        sa.Column("reg_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("student_id", sa.Integer(), nullable=False),
        sa.Column("qr_token", sa.String(length=64), nullable=False),
        sa.Column("checked_in", sa.Boolean(), nullable=False),
        sa.Column("checked_in_at", sa.DateTime(), nullable=True),
        sa.Column("registered_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["event_id"], ["events.event_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["student_id"], ["student_profiles.student_id"],
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("reg_id"),
        sa.UniqueConstraint("event_id", "student_id", name="uq_registration_unique"),
        sa.UniqueConstraint("qr_token"),
        comment="Event registrations with QR-based check-in",
    )
    op.create_index("ix_event_registrations_event_id", "event_registrations", ["event_id"])
    op.create_index("ix_event_registrations_student_id", "event_registrations", ["student_id"])
    op.create_index("ix_event_registrations_qr_token", "event_registrations",
                    ["qr_token"], unique=True)
    op.create_index("ix_event_registrations_checked_in", "event_registrations", ["checked_in"])
    op.create_index("ix_event_registrations_checked_in_at", "event_registrations",
                    ["checked_in_at"])
    op.create_index("ix_event_registrations_registered_at", "event_registrations",
                    ["registered_at"])
    op.create_index("ix_registration_event_checked", "event_registrations",
                    ["event_id", "checked_in"])

    # ── 11. lost_found_items ─────────────────────────────────────────────────
    op.create_table(
        "lost_found_items",
        sa.Column("item_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reported_by", sa.Integer(), nullable=False),
        sa.Column("type", ITEM_TYPE, nullable=False),
        sa.Column("title", sa.String(length=150), nullable=False),
        sa.Column("category", sa.String(length=60), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("location", sa.String(length=120), nullable=True),
        sa.Column("image_url", sa.String(length=500), nullable=True),
        sa.Column("status", ITEM_STATUS, nullable=False),
        sa.Column("reported_date", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["reported_by"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("item_id"),
        comment="Lost and found listings",
    )
    op.create_index("ix_lost_found_items_reported_by", "lost_found_items", ["reported_by"])
    op.create_index("ix_lost_found_items_type", "lost_found_items", ["type"])
    op.create_index("ix_lost_found_items_title", "lost_found_items", ["title"])
    op.create_index("ix_lost_found_items_category", "lost_found_items", ["category"])
    op.create_index("ix_lost_found_items_status", "lost_found_items", ["status"])
    op.create_index("ix_lost_found_items_reported_date", "lost_found_items", ["reported_date"])
    op.create_index("ix_lost_found_items_created_at", "lost_found_items", ["created_at"])
    op.create_index("ix_lostfound_type_status", "lost_found_items", ["type", "status"])
    op.create_index("ix_lostfound_category_date", "lost_found_items",
                    ["category", "reported_date"])

    # ── 12. notices ──────────────────────────────────────────────────────────
    op.create_table(
        "notices",
        sa.Column("notice_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("posted_by", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("target_role", ROLE, nullable=True),
        sa.Column("target_dept", sa.String(length=80), nullable=True),
        sa.Column("is_pinned", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=NOW, nullable=False),
        sa.ForeignKeyConstraint(["posted_by"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("notice_id"),
        comment="Role- and department-targeted notices",
    )
    op.create_index("ix_notices_posted_by", "notices", ["posted_by"])
    op.create_index("ix_notices_title", "notices", ["title"])
    op.create_index("ix_notices_target_role", "notices", ["target_role"])
    op.create_index("ix_notices_target_dept", "notices", ["target_dept"])
    op.create_index("ix_notices_is_pinned", "notices", ["is_pinned"])
    op.create_index("ix_notices_created_at", "notices", ["created_at"])
    op.create_index("ix_notice_target_created", "notices", ["target_role", "created_at"])
    op.create_index("ix_notice_dept_created", "notices", ["target_dept", "created_at"])

    # ── 13. audit_logs ───────────────────────────────────────────────────────
    # NOTE: no request context yet — 0004 adds method / path / status_code.
    op.create_table(
        "audit_logs",
        sa.Column("log_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=80), nullable=False),
        sa.Column("entity", sa.String(length=60), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("timestamp", sa.DateTime(), server_default=NOW, nullable=False),
        # SET NULL, never CASCADE: deleting an account must not erase the record
        # of what that account did.
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("log_id"),
        comment="Security and administrative audit trail",
    )
    op.create_index("ix_audit_logs_user_id", "audit_logs", ["user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])
    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity"])
    op.create_index("ix_audit_logs_entity_id", "audit_logs", ["entity_id"])
    op.create_index("ix_audit_logs_timestamp", "audit_logs", ["timestamp"])
    op.create_index("ix_audit_entity_timestamp", "audit_logs", ["entity", "timestamp"])
    op.create_index("ix_audit_user_timestamp", "audit_logs", ["user_id", "timestamp"])


def downgrade() -> None:
    # Reverse dependency order, so no foreign key is left dangling.
    for table in (
        "audit_logs", "notices", "lost_found_items", "event_registrations", "events",
        "complaints", "assignments", "results", "attendance", "class_schedules",
        "subjects", "student_profiles", "users",
    ):
        op.drop_table(table)
