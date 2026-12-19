"""Move already-created late renewal tasks off their clamped 'today' deadline."""
from datetime import date, timedelta

from alembic import op
from sqlalchemy import text

revision = "0005_renewal_fallback_due"
down_revision = "0004_quote_auto_rejected"
branch_labels = None
depends_on = None

RENEWAL_LEAD_DAYS = 60
RENEWAL_WINDOW_DAYS = 14


def _as_date(value) -> date | None:
    if value is None:
        return None
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value)[:10])


def upgrade() -> None:
    connection = op.get_bind()
    rows = connection.execute(
        text(
            """
            SELECT t.id, t.start_date AS start_date, p.end_date AS end_date
            FROM tasks t
            JOIN issued_policies p ON p.id = t.policy_id
            WHERE t.task_type = 'renewal'
              AND t.policy_id IS NOT NULL
              AND t.schedule_manually_edited = 0
              AND t.status IN ('open', 'in_progress')
              AND t.start_date = t.due_date
            """
        )
    ).mappings().all()
    for row in rows:
        start = _as_date(row["start_date"])
        end = _as_date(row["end_date"])
        if start is None or end is None:
            continue
        if end - timedelta(days=RENEWAL_LEAD_DAYS) >= start:
            continue
        red_zone_start = end - timedelta(days=RENEWAL_WINDOW_DAYS)
        due = red_zone_start if red_zone_start > start else end
        if due == start:
            continue
        connection.execute(
            text(
                "UPDATE tasks SET due_date = :due, base_due_date = :due WHERE id = :id"
            ),
            {"due": due.isoformat(), "id": row["id"]},
        )


def downgrade() -> None:
    # A data correction; there is no meaningful automatic downgrade.
    pass
