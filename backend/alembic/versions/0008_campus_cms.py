"""Versioned campus configuration and durable automation queue."""
from alembic import op
import sqlalchemy as sa

revision: str = "0008"
down_revision: str = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "cms_revisions",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=False),
        sa.Column("state", sa.String(12), nullable=False, index=True),
        sa.Column("document", sa.JSON, nullable=False),
        sa.Column("actor_id", sa.Integer, sa.ForeignKey("users.user_id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_table(
        "automation_jobs",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("revision_id", sa.Integer, sa.ForeignKey("cms_revisions.id"), nullable=False),
        sa.Column("event", sa.String(40), nullable=False),
        sa.Column("entity_id", sa.Integer, nullable=False),
        sa.Column("rule_name", sa.String(80), nullable=False),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column("message", sa.String(200), nullable=False),
        sa.Column("status", sa.String(16), index=True, nullable=False),
        sa.Column("minute", sa.DateTime),
        sa.Column("slot", sa.Integer),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.UniqueConstraint("event", "entity_id", "rule_name", name="uq_cms_event_rule"),
        sa.UniqueConstraint("minute", "slot", name="uq_cms_minute_slot"),
    )


def downgrade():
    op.drop_table("automation_jobs")
    op.drop_table("cms_revisions")
