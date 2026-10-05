"""Add product-specific JSON data to insurance requests.

Revision ID: 0013_request_product_data
Revises: 0012_client_vehicle_links
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0013_request_product_data"
down_revision = "0012_client_vehicle_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "requests",
        sa.Column("product_data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("requests", "product_data_json")
