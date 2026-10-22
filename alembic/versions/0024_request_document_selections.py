"""Persist selected reusable documents for each insurance request.

Revision ID: 0024_request_document_selections
Revises: 0023_request_data_snapshots
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0024_request_document_selections"
down_revision = "0023_request_data_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "request_document_selections",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "client_document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("client_documents.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("selected_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "request_id",
            "client_document_id",
            name="uq_request_document_selections_request_document",
        ),
    )
    op.create_index(
        "ix_request_document_selections_request_id",
        "request_document_selections",
        ["request_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_request_document_selections_request_id",
        table_name="request_document_selections",
    )
    op.drop_table("request_document_selections")
