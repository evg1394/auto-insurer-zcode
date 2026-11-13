"""Allow a policy to be recorded before its number is known (unpaid policies)."""

import sqlalchemy as sa
from alembic import op

revision = "0031_policy_number_optional"
down_revision = "0030_integration_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("issued_policies", "policy_number", existing_type=sa.String(100), nullable=True)


def downgrade() -> None:
    op.execute("UPDATE issued_policies SET policy_number = 'БЕЗ-НОМЕРА-' || id::text WHERE policy_number IS NULL")
    op.alter_column("issued_policies", "policy_number", existing_type=sa.String(100), nullable=False)
