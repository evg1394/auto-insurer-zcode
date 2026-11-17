"""Store scanned files next to client documents (bytes on disk, metadata in the database)."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0032_client_document_files"
down_revision = "0031_policy_number_optional"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_document_files",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "document_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("client_documents.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("stored_name", sa.String(120), nullable=False),
        sa.Column("content_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_client_document_files_document_id", "client_document_files", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_client_document_files_document_id", table_name="client_document_files")
    op.drop_table("client_document_files")
