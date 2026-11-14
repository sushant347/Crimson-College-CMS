"""Record request context on every audit entry.

Why
---
The audit trail is now written by a global interceptor that sees every mutating
request, not only by hand-placed calls inside routers. For those automatic
entries the action name alone is not enough evidence:

* without ``status_code`` the trail cannot distinguish a delete that **succeeded**
  from one the server **rejected** — which is exactly the question an audit is
  asked;
* without ``method`` and ``path`` an entry cannot be tied back to the request
  that produced it.

``user_agent`` is kept short and truncated at the application layer; it is a
weak signal but useful when investigating whether an action came from the web
app or a script.

All four columns are nullable so the migration is safe against the rows already
written by the hand-placed calls, which have no request context.

Revision ID: 0004
Revises: 0003
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: Union[str, None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("audit_logs", sa.Column("method", sa.String(length=10), nullable=True))
    op.add_column("audit_logs", sa.Column("path", sa.String(length=255), nullable=True))
    op.add_column("audit_logs", sa.Column("status_code", sa.Integer(), nullable=True))
    op.add_column("audit_logs", sa.Column("user_agent", sa.String(length=255), nullable=True))

    op.create_index("ix_audit_logs_method", "audit_logs", ["method"])
    op.create_index("ix_audit_logs_status_code", "audit_logs", ["status_code"])
    # Serves the dashboard's "show me every FAILED_LOGIN this week" query.
    op.create_index("ix_audit_action_timestamp", "audit_logs", ["action", "timestamp"])


def downgrade() -> None:
    op.drop_index("ix_audit_action_timestamp", table_name="audit_logs")
    op.drop_index("ix_audit_logs_status_code", table_name="audit_logs")
    op.drop_index("ix_audit_logs_method", table_name="audit_logs")
    op.drop_column("audit_logs", "user_agent")
    op.drop_column("audit_logs", "status_code")
    op.drop_column("audit_logs", "path")
    op.drop_column("audit_logs", "method")
