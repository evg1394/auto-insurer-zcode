"""Store original schedule for smart recurring tasks.

Revision ID: 0006_task_schedule_baseline
Revises: 0005_tasks
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_task_schedule_baseline"
down_revision = "0005_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("tasks", sa.Column("base_start_date", sa.Date(), nullable=True))
    op.add_column("tasks", sa.Column("base_due_date", sa.Date(), nullable=True))
    op.execute("UPDATE tasks SET base_start_date = start_date, base_due_date = due_date")
    op.alter_column("tasks", "base_start_date", nullable=False)
    op.alter_column("tasks", "base_due_date", nullable=False)


def downgrade() -> None:
    op.drop_column("tasks", "base_due_date")
    op.drop_column("tasks", "base_start_date")
