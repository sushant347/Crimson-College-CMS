"""Add login_attempts, so authentication can be throttled.

Why
---
Before this, ``POST /auth/login`` accepted unlimited guesses. bcrypt makes each
guess expensive, but "expensive" is not "impossible": an attacker with a
password list and patience will get through, and nothing in the system would
have noticed.

The table is deliberately separate from ``audit_logs``:

* it is written on the hot path of every login, so it must stay narrow;
* it is keyed by **email** rather than ``user_id``, because the attempts most
  worth counting are the ones that matched no account at all.

Rows are disposable. Anything older than the lockout window can be deleted
without losing information.

Revision ID: 0005
Revises: 0004
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: Union[str, None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "login_attempts",
        sa.Column("attempt_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("successful", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("user_agent", sa.String(length=255), nullable=True),
        sa.Column("attempted_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("attempt_id"),
        comment="Authentication attempts, used to throttle brute force",
    )
    op.create_index("ix_login_attempts_email", "login_attempts", ["email"])
    op.create_index("ix_login_attempts_ip_address", "login_attempts", ["ip_address"])
    op.create_index("ix_login_attempts_successful", "login_attempts", ["successful"])
    op.create_index("ix_login_attempts_attempted_at", "login_attempts", ["attempted_at"])
    # The composite indexes the throttle actually queries on every login.
    op.create_index("ix_login_attempt_email_time", "login_attempts", ["email", "attempted_at"])
    op.create_index("ix_login_attempt_ip_time", "login_attempts", ["ip_address", "attempted_at"])


def downgrade() -> None:
    op.drop_index("ix_login_attempt_ip_time", table_name="login_attempts")
    op.drop_index("ix_login_attempt_email_time", table_name="login_attempts")
    op.drop_index("ix_login_attempts_attempted_at", table_name="login_attempts")
    op.drop_index("ix_login_attempts_successful", table_name="login_attempts")
    op.drop_index("ix_login_attempts_ip_address", table_name="login_attempts")
    op.drop_index("ix_login_attempts_email", table_name="login_attempts")
    op.drop_table("login_attempts")
