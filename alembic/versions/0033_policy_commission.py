"""Commission (КВ) on an issued policy: how much the agent earned on it."""

import sqlalchemy as sa
from alembic import op

revision = "0033_policy_commission"
down_revision = "0032_client_document_files"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "issued_policies",
        sa.Column("commission_amount", sa.Numeric(12, 2), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("issued_policies", "commission_amount")
