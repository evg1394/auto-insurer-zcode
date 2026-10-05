"""Add CRM tasks and annual recurrence foundation.

Revision ID: 0005_tasks
Revises: 0004_client_relationships
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_tasks"
down_revision = "0004_client_relationships"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="open"),
        sa.Column("task_type", sa.String(length=30), nullable=False, server_default="general"),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("recurrence", sa.String(length=30), nullable=False, server_default="none"),
        sa.Column("recurrence_years", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("schedule_manually_edited", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("due_date >= start_date", name="ck_task_dates"),
        sa.CheckConstraint("recurrence_years >= 1", name="ck_task_recurrence_years"),
    )
    op.create_index("ix_tasks_status_due_date", "tasks", ["status", "due_date"])
    op.create_index("ix_tasks_client_id", "tasks", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_client_id", table_name="tasks")
    op.drop_index("ix_tasks_status_due_date", table_name="tasks")
    op.drop_table("tasks")
