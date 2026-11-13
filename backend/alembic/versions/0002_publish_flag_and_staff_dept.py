"""Add result publishing workflow and staff department scoping.

Two schema changes, both required by the Academic and Complaint modules:

1. ``results.published`` → ``results.is_published``, plus ``published_at`` and
   ``published_by`` so the act of publishing is attributable. Marks entered by
   a teacher stay invisible to students until a Faculty member publishes them.

2. ``users.department`` (nullable) so a Faculty member can be scoped to a
   department and see the complaints raised by students in it. NULL means
   "not department-scoped" — correct for students (whose department lives on
   ``student_profiles``) and for Admins, who see everything.

Revision ID: 0002
Revises: 0001
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── 1. Result publishing workflow ────────────────────────────────────────
    # alter_column rather than drop+add, so existing marks keep their flag.
    op.alter_column(
        "results",
        "published",
        new_column_name="is_published",
        existing_type=sa.Boolean(),
        existing_nullable=False,
    )
    op.add_column("results", sa.Column("published_at", sa.DateTime(), nullable=True))
    op.add_column("results", sa.Column("published_by", sa.Integer(), nullable=True))

    # batch_alter_table rather than a bare create_foreign_key: SQLite cannot
    # ALTER a constraint at all, and batch mode makes Alembic rebuild the table
    # instead. MySQL issues a plain ALTER and ignores the wrapper, so the
    # production path is unchanged — but the chain can now be exercised end to
    # end on SQLite in tests and CI.
    with op.batch_alter_table("results") as batch_op:
        batch_op.create_foreign_key(
            "fk_results_published_by_users", "users",
            ["published_by"], ["user_id"], ondelete="SET NULL",
        )
    op.create_index("ix_result_published", "results", ["is_published", "created_at"])

    # Backfill: anything already visible to students counts as published now.
    op.execute(
        "UPDATE results SET published_at = created_at WHERE is_published = true"
    )

    # ── 2. Staff department ──────────────────────────────────────────────────
    op.add_column("users", sa.Column("department", sa.String(length=80), nullable=True))
    op.create_index("ix_users_department", "users", ["department"])


def downgrade() -> None:
    op.drop_index("ix_users_department", table_name="users")
    op.drop_column("users", "department")

    op.drop_index("ix_result_published", table_name="results")
    with op.batch_alter_table("results") as batch_op:
        batch_op.drop_constraint("fk_results_published_by_users", type_="foreignkey")
    op.drop_column("results", "published_by")
    op.drop_column("results", "published_at")
    op.alter_column(
        "results",
        "is_published",
        new_column_name="published",
        existing_type=sa.Boolean(),
        existing_nullable=False,
    )
