"""Refresh-token revocation and self-service password reset.

Two gaps this closes.

**A stolen refresh token could not be revoked.** It stayed valid for its full
seven days with no kill switch — the well-known cost of stateless JWTs. Adding
``users.token_version`` gives every account a counter that is embedded in each
token it issues; bumping the counter invalidates every token minted before it.
The victim's natural response to a suspected compromise — change the password —
now actually ends the attacker's session.

**Only an Admin could reset a password.** ``password_reset_tokens`` provides a
self-service path. The token is stored as a **SHA-256 digest**, never in
plaintext: a database leak would otherwise be a working account takeover for
every pending reset. The plaintext exists exactly once, in the email.

Revision ID: 0006
Revises: 0005
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: Union[str, None] = "0005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── Refresh-token revocation ─────────────────────────────────────────────
    # server_default="0" so existing rows get a valid version without a
    # separate backfill; every token already in circulation was minted with an
    # implicit version 0 and therefore stays valid until its own expiry.
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
    )

    # ── Password reset ───────────────────────────────────────────────────────
    op.create_table(
        "password_reset_tokens",
        sa.Column("token_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column("requested_ip", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("token_id"),
        sa.UniqueConstraint("token_hash"),
        comment="Single-use, time-limited password reset permits",
    )
    op.create_index("ix_password_reset_tokens_user_id", "password_reset_tokens", ["user_id"])
    op.create_index("ix_password_reset_tokens_token_hash", "password_reset_tokens",
                    ["token_hash"], unique=True)
    op.create_index("ix_password_reset_tokens_expires_at", "password_reset_tokens",
                    ["expires_at"])
    op.create_index("ix_password_reset_tokens_used_at", "password_reset_tokens", ["used_at"])
    op.create_index("ix_password_reset_tokens_created_at", "password_reset_tokens",
                    ["created_at"])
    # The exact lookup a reset attempt performs.
    op.create_index("ix_reset_token_hash_expiry", "password_reset_tokens",
                    ["token_hash", "expires_at"])
    op.create_index("ix_reset_user_created", "password_reset_tokens",
                    ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_reset_user_created", table_name="password_reset_tokens")
    op.drop_index("ix_reset_token_hash_expiry", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_created_at", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_used_at", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_expires_at", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_token_hash", table_name="password_reset_tokens")
    op.drop_index("ix_password_reset_tokens_user_id", table_name="password_reset_tokens")
    op.drop_table("password_reset_tokens")

    op.drop_column("users", "token_version")
