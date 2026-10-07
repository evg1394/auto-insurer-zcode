"""Link operational tasks to insurance requests.

Revision ID: 0017_task_request_link
Revises: 0016_vehicle_foreign_reg
"""

import sqlalchemy as sa
from alembic import op


revision = "0017_task_request_link"
down_revision = "0016_vehicle_foreign_reg"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("request_id", sa.UUID(), nullable=True),
    )
    op.create_foreign_key(
        "fk_tasks_request_id",
        "tasks",
        "requests",
        ["request_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_tasks_request_id", "tasks", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_request_id", table_name="tasks")
    op.drop_constraint("fk_tasks_request_id", "tasks", type_="foreignkey")
    op.drop_column("tasks", "request_id")
