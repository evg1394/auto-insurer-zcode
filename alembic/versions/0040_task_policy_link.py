"""Link automatic renewal tasks to the policy they are about, not just by title."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0040_task_policy_link"
down_revision = "0039_activity_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "tasks", sa.Column("policy_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_tasks_policy_id",
        "tasks",
        "issued_policies",
        ["policy_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_tasks_policy_id", "tasks", ["policy_id"])


def downgrade() -> None:
    op.drop_index("ix_tasks_policy_id", table_name="tasks")
    op.drop_constraint("fk_tasks_policy_id", "tasks", type_="foreignkey")
    op.drop_column("tasks", "policy_id")
