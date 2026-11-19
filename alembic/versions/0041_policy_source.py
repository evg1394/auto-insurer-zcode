"""A policy may come from outside the CRM: mark where each policy came from."""

import sqlalchemy as sa
from alembic import op

revision = "0041_policy_source"
down_revision = "0040_task_policy_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "issued_policies",
        sa.Column(
            "source",
            sa.String(20),
            nullable=False,
            server_default=sa.text("'crm'"),
        ),
    )
    op.create_index("ix_issued_policies_source", "issued_policies", ["source"])


def downgrade() -> None:
    op.drop_index("ix_issued_policies_source", table_name="issued_policies")
    op.drop_column("issued_policies", "source")
