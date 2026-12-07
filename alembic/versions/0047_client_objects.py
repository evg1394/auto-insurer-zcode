"""Non-vehicle insured objects (flats, houses, land, rooms, apartments)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0047_client_objects"
down_revision = "0046_client_legal_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_objects",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("object_type", sa.String(30), nullable=False, server_default="other"),
        sa.Column("title", sa.String(255), nullable=True),
        sa.Column("area", sa.Numeric(10, 2), nullable=True),
        sa.Column("address", sa.String(500), nullable=True),
        sa.Column("cadastral_number", sa.String(50), nullable=True),
        sa.Column("market_value", sa.Numeric(14, 2), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
    )
    op.create_index("ix_client_objects_client_id", "client_objects", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_client_objects_client_id", table_name="client_objects")
    op.drop_table("client_objects")
