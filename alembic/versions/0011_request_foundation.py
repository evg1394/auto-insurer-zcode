"""Create insurance request foundation tables.

Revision ID: 0011_request_foundation
Revises: 0010_vehicle_legacy_norm
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0011_request_foundation"
down_revision = "0010_vehicle_legacy_norm"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("insurance_type", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="new"),
        sa.Column("source", sa.String(length=30), nullable=False, server_default="manual"),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_requests_client_id", "requests", ["client_id"])
    op.create_index("ix_requests_status", "requests", ["status"])
    op.create_index("ix_requests_insurance_type", "requests", ["insurance_type"])
    op.create_index("ix_requests_created_at", "requests", ["created_at"])

    op.create_table(
        "request_participants",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=False),
        sa.Column("role_data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["request_id"], ["requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_request_participants_request_id", "request_participants", ["request_id"])
    op.create_index("ix_request_participants_client_id", "request_participants", ["client_id"])
    op.create_index(
        "ix_request_participants_request_role",
        "request_participants",
        ["request_id", "role"],
    )

    op.create_table(
        "insured_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("object_type", sa.String(length=30), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vehicle_id", name="uq_insured_objects_vehicle_id"),
    )
    op.create_index("ix_insured_objects_object_type", "insured_objects", ["object_type"])
    op.create_index("ix_insured_objects_vehicle_id", "insured_objects", ["vehicle_id"])

    op.create_table(
        "request_objects",
        sa.Column("request_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("insured_object_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=30), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["request_id"], ["requests.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["insured_object_id"], ["insured_objects.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("request_id", "insured_object_id"),
    )
    op.create_index("ix_request_objects_insured_object_id", "request_objects", ["insured_object_id"])


def downgrade() -> None:
    op.drop_index("ix_request_objects_insured_object_id", table_name="request_objects")
    op.drop_table("request_objects")

    op.drop_index("ix_insured_objects_vehicle_id", table_name="insured_objects")
    op.drop_index("ix_insured_objects_object_type", table_name="insured_objects")
    op.drop_table("insured_objects")

    op.drop_index("ix_request_participants_request_role", table_name="request_participants")
    op.drop_index("ix_request_participants_client_id", table_name="request_participants")
    op.drop_index("ix_request_participants_request_id", table_name="request_participants")
    op.drop_table("request_participants")

    op.drop_index("ix_requests_created_at", table_name="requests")
    op.drop_index("ix_requests_insurance_type", table_name="requests")
    op.drop_index("ix_requests_status", table_name="requests")
    op.drop_index("ix_requests_client_id", table_name="requests")
    op.drop_table("requests")
