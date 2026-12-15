"""Store the amount of an imported deal in a field, not in the comment text."""

import sqlalchemy as sa
from alembic import op

revision = "0049_deal_amount"
down_revision = "0048_renewal_parent_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("requests", sa.Column("deal_amount", sa.Numeric(12, 2), nullable=True))


def downgrade() -> None:
    op.drop_column("requests", "deal_amount")
