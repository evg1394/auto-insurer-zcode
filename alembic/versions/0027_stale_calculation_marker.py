"""Track requests that need a fresh calculation after the effective date."""

import sqlalchemy as sa
from alembic import op

revision = "0027_stale_calc_marker"
down_revision = "0026_issued_policies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "requests",
        sa.Column("needs_fresh_calculation", sa.Boolean(), nullable=False, server_default=sa.false()),
    )


def downgrade() -> None:
    op.drop_column("requests", "needs_fresh_calculation")
