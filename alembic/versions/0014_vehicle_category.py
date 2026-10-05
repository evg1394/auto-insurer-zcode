"""Add vehicle category for OSAGO experience selection.

Revision ID: 0014_vehicle_category
Revises: 0013_request_product_data
"""

import sqlalchemy as sa
from alembic import op


revision = "0014_vehicle_category"
down_revision = "0013_request_product_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("vehicle_category", sa.String(length=1), nullable=True))


def downgrade() -> None:
    op.drop_column("vehicles", "vehicle_category")
