"""Automatic request tasks are named «Заявка: …», not «Взять в работу: …»."""

from alembic import op

revision = "0034_request_task_title"
down_revision = "0033_policy_commission"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE tasks SET title = replace(title, 'Взять в работу:', 'Заявка:') "
        "WHERE task_type = 'request' AND title LIKE 'Взять в работу:%'"
    )


def downgrade() -> None:
    op.execute(
        "UPDATE tasks SET title = replace(title, 'Заявка:', 'Взять в работу:') "
        "WHERE task_type = 'request' AND title LIKE 'Заявка:%'"
    )
