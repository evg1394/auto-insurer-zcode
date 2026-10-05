"""Add links between client records.

Revision ID: 0004_client_relationships
Revises: 0003_client_contact_semantics
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0004_client_relationships"
down_revision = "0003_client_contact_semantics"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_relationships",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("related_client_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relationship_type", sa.String(length=20), nullable=False, server_default="family"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["related_client_id"], ["clients.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "client_id", "related_client_id", "relationship_type",
            name="uq_client_relationship_pair_type",
        ),
    )
    op.create_check_constraint(
        "ck_client_relationship_not_self",
        "client_relationships",
        "client_id <> related_client_id",
    )


def downgrade() -> None:
    op.drop_constraint("ck_client_relationship_not_self", "client_relationships", type_="check")
    op.drop_table("client_relationships")
