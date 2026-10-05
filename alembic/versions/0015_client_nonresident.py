"""Add nonresident flag to clients.

Revision ID: 0015_client_nonresident
Revises: 0014_vehicle_category
"""

import sqlalchemy as sa
from alembic import op


revision = "0015_client_nonresident"
down_revision = "0014_vehicle_category"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "clients",
        sa.Column("is_nonresident", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.alter_column("clients", "is_nonresident", server_default=None)


def downgrade() -> None:
    op.drop_column("clients", "is_nonresident")
