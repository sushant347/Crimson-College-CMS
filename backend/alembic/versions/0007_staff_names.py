"""Give every account a name.

Staff had none. A ``Subject`` points at a ``User``, and a ``User`` carried only
an email address, so the only thing a timetable, a subject list or the marks
screen could print for a lecturer was ``sudip.bahadur.baral@crimson.edu.np``.
Students were unaffected because their name lives on ``student_profiles`` — but
that row does not exist for a teacher, a head of department or an admin.

The column is nullable because it has to be: rows already in the table have no
name to backfill from. ``User.display_name`` covers that case by deriving a
readable name from the address, so nothing renders blank in the meantime.

Indexed because the admin's user list searches on it.

Revision ID: 0007
Revises: 0006
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: Union[str, None] = "0006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("full_name", sa.String(length=120), nullable=True))
    op.create_index("ix_users_full_name", "users", ["full_name"])


def downgrade() -> None:
    op.drop_index("ix_users_full_name", table_name="users")
    op.drop_column("users", "full_name")
