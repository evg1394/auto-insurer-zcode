"""Remove automatic «next action» tasks that duplicated request stages."""
from alembic import op

revision = "0002_remove_request_stage_tasks"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("DELETE FROM tasks WHERE task_type = 'request'")


def downgrade() -> None:
    pass
