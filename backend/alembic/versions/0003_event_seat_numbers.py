"""Add explicit seat numbers so the database enforces event capacity.

Why
---
Registration previously counted existing rows and then inserted — a
check-then-act race. Two concurrent requests can both read "one seat left" and
both insert, overselling the event. A concurrency test (12 simultaneous requests
for 4 seats) reproduced this: all 12 succeeded.

``SELECT … FOR UPDATE`` alone is not a sufficient fix, because it is only
honoured by backends that implement row locking; a correctness guarantee should
not depend on that.

Fix
---
Every registration claims an explicit ``seat_no``, and a unique constraint on
``(event_id, seat_no)`` means the database itself rejects a duplicate claim. The
application computes the next seat, attempts the insert, and retries on
``IntegrityError`` — so a lost race costs one retry instead of an oversold event.

Existing rows are backfilled in registration order, which preserves who got in
first.

Revision ID: 0003
Revises: 0002
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Added nullable first so the backfill can run before the NOT NULL is applied.
    op.add_column("event_registrations", sa.Column("seat_no", sa.Integer(), nullable=True))

    # ── Backfill in registration order, per event ───────────────────────────
    connection = op.get_bind()
    rows = connection.execute(
        sa.text(
            "SELECT reg_id, event_id FROM event_registrations "
            "ORDER BY event_id, registered_at, reg_id"
        )
    ).fetchall()

    seat_counter: dict[int, int] = {}
    for reg_id, event_id in rows:
        seat_counter[event_id] = seat_counter.get(event_id, 0) + 1
        connection.execute(
            sa.text("UPDATE event_registrations SET seat_no = :seat WHERE reg_id = :rid"),
            {"seat": seat_counter[event_id], "rid": reg_id},
        )

    # Batch mode for the same reason as 0002: SQLite cannot ALTER a column or a
    # constraint in place, and this keeps the chain runnable on both backends.
    with op.batch_alter_table("event_registrations") as batch_op:
        batch_op.alter_column("seat_no", existing_type=sa.Integer(), nullable=False)
        batch_op.create_unique_constraint(
            "uq_registration_seat", ["event_id", "seat_no"]
        )


def downgrade() -> None:
    with op.batch_alter_table("event_registrations") as batch_op:
        batch_op.drop_constraint("uq_registration_seat", type_="unique")
    op.drop_column("event_registrations", "seat_no")
