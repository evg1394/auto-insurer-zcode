"""Add immutable versioned request data snapshots.

Revision ID: 0023_request_data_snapshots
Revises: 0022_passport_stays_on_client
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0023_request_data_snapshots"
down_revision = "0022_passport_stays_on_client"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "request_data_snapshots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("snapshot_type", sa.String(40), nullable=False, server_default="application"),
        sa.Column("data_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("request_id", "version", name="uq_request_data_snapshots_request_version"),
    )
    op.create_index(
        "ix_request_data_snapshots_request_id",
        "request_data_snapshots",
        ["request_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_request_data_snapshots_request_id", table_name="request_data_snapshots")
    op.drop_table("request_data_snapshots")
