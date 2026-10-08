"""Add historical driver license storage.

Revision ID: 0019_driver_license_history
Revises: 0018_client_passport
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0019_driver_license_history"
down_revision = "0018_client_passport"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "driver_licenses",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("is_foreign", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("license_country", sa.String(length=100)),
        sa.Column("series", sa.String(length=20)),
        sa.Column("number", sa.String(length=20), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date()),
        sa.Column("issued_by", sa.String(length=255)),
        sa.Column("holder_last_name", sa.String(length=100)),
        sa.Column("holder_first_name", sa.String(length=100)),
        sa.Column("holder_middle_name", sa.String(length=100)),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index(
        "uq_driver_licenses_current_client",
        "driver_licenses",
        ["client_id"],
        unique=True,
        postgresql_where=sa.text("is_current = true"),
    )
    op.create_index(
        "ix_driver_licenses_client_id",
        "driver_licenses",
        ["client_id"],
    )

    op.create_table(
        "driver_license_categories",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "driver_license_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("driver_licenses.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("category", sa.String(length=1), nullable=False),
        sa.Column("experience_start_date", sa.Date(), nullable=False),
        sa.Column("expiry_date", sa.Date()),
        sa.Column("restrictions", sa.String(length=255)),
        sa.UniqueConstraint(
            "driver_license_id",
            "category",
            name="uq_driver_license_category",
        ),
    )
    op.create_index(
        "ix_driver_license_categories_license_id",
        "driver_license_categories",
        ["driver_license_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_driver_license_categories_license_id",
        table_name="driver_license_categories",
    )
    op.drop_table("driver_license_categories")
    op.drop_index("ix_driver_licenses_client_id", table_name="driver_licenses")
    op.drop_index("uq_driver_licenses_current_client", table_name="driver_licenses")
    op.drop_table("driver_licenses")
