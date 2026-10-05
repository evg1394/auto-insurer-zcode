"""Normalize vehicle ownership into reusable client-vehicle links.

Revision ID: 0012_client_vehicle_links
Revises: 0011_request_foundation
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012_client_vehicle_links"
down_revision = "0011_request_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_vehicle_links",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "vehicle_id", name="uq_client_vehicle_links_pair"),
    )
    op.create_index("ix_client_vehicle_links_client_id", "client_vehicle_links", ["client_id"])
    op.create_index("ix_client_vehicle_links_vehicle_id", "client_vehicle_links", ["vehicle_id"])

    op.execute(
        sa.text(
            """
            INSERT INTO client_vehicle_links (id, client_id, vehicle_id)
            SELECT gen_random_uuid(), client_id, id
            FROM vehicles
            WHERE client_id IS NOT NULL
            """
        )
    )

    op.drop_index("ix_vehicles_client_id_active", table_name="vehicles")
    op.drop_column("vehicles", "client_id")


def downgrade() -> None:
    op.add_column(
        "vehicles",
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_vehicles_client_id_clients",
        "vehicles",
        "clients",
        ["client_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_vehicles_client_id_active",
        "vehicles",
        ["client_id"],
        postgresql_where=sa.text("archived_at IS NULL"),
    )

    op.execute(
        sa.text(
            """
            UPDATE vehicles AS v
            SET client_id = links.client_id
            FROM (
                SELECT DISTINCT ON (vehicle_id)
                    vehicle_id, client_id
                FROM client_vehicle_links
                ORDER BY vehicle_id, created_at, id
            ) AS links
            WHERE links.vehicle_id = v.id
            """
        )
    )

    op.drop_index("ix_client_vehicle_links_vehicle_id", table_name="client_vehicle_links")
    op.drop_index("ix_client_vehicle_links_client_id", table_name="client_vehicle_links")
    op.drop_table("client_vehicle_links")
