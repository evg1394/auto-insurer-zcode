"""Add foreign registration flag to vehicles.

Revision ID: 0016_vehicle_foreign_registration
Revises: 0015_client_nonresident
"""

import sqlalchemy as sa
from alembic import op


revision = "0016_vehicle_foreign_registration"
down_revision = "0015_client_nonresident"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column("is_foreign_registered", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("vehicles", "is_foreign_registered", server_default=None)


def downgrade() -> None:
    op.drop_column("vehicles", "is_foreign_registered")
