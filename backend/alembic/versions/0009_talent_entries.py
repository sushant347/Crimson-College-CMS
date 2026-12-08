"""Campus talent submissions and independent review."""
import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str = "0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "talent_entries",
        sa.CheckConstraint("status IN ('pending','approved','declined','withdrawn','removed')", name="ck_talent_status"),
        sa.CheckConstraint("featured = false OR status = 'approved'", name="ck_talent_featured"),
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("student_id", sa.Integer, sa.ForeignKey("student_profiles.student_id", ondelete="CASCADE"), nullable=False, index=True),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("skill", sa.String(60), nullable=False),
        sa.Column("summary", sa.String(800), nullable=False),
        sa.Column("evidence", sa.Text, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("featured", sa.Boolean, nullable=False),
        sa.Column("feedback", sa.String(500)),
        sa.Column("reviewer_id", sa.Integer, sa.ForeignKey("users.user_id", ondelete="SET NULL")),
        sa.Column("created_at", sa.DateTime, nullable=False),
    )
    op.create_index("ix_talent_status_id", "talent_entries", ["status", "id"])


def downgrade():
    op.drop_table("talent_entries")
