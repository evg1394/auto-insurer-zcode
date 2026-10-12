"""Add reusable client address history.

Revision ID: 0020_client_addresses
Revises: 0019_driver_license_history
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0020_client_addresses"
down_revision = "0019_driver_license_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_addresses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("client_id", postgresql.UUID(as_uuid=True),
                  sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False),
        sa.Column("full_address", sa.String(500), nullable=False),
        sa.Column("fias_id", sa.String(100)),
        sa.Column("kladr_id", sa.String(100)),
        sa.Column("postal_code", sa.String(20)),
        sa.Column("region", sa.String(150)),
        sa.Column("region_fias_id", sa.String(100)),
        sa.Column("city", sa.String(150)),
        sa.Column("city_fias_id", sa.String(100)),
        sa.Column("settlement", sa.String(150)),
        sa.Column("street", sa.String(200)),
        sa.Column("house", sa.String(100)),
        sa.Column("flat", sa.String(50)),
        sa.Column("geo_lat", sa.String(30)),
        sa.Column("geo_lon", sa.String(30)),
        sa.Column("source", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_client_addresses_client_id", "client_addresses", ["client_id"])
    op.create_index(
        "uq_client_addresses_current_client", "client_addresses", ["client_id"],
        unique=True, postgresql_where=sa.text("is_current = true"),
    )


def downgrade() -> None:
    op.drop_index("uq_client_addresses_current_client", table_name="client_addresses")
    op.drop_index("ix_client_addresses_client_id", table_name="client_addresses")
    op.drop_table("client_addresses")
