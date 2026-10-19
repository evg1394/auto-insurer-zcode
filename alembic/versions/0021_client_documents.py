"""Add reusable client document metadata and preserve legacy passports.

Revision ID: 0021_client_documents
Revises: 0020_client_addresses
"""
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0021_client_documents"
down_revision = "0020_client_addresses"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "client_documents",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "client_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clients.id", ondelete="CASCADE"), nullable=False,
        ),
        sa.Column(
            "vehicle_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=True,
        ),
        sa.Column("document_type", sa.String(40), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("series", sa.String(50)),
        sa.Column("number", sa.String(100)),
        sa.Column("department_code", sa.String(20)),
        sa.Column("issued_by", sa.String(500)),
        sa.Column("issue_date", sa.Date()),
        sa.Column("expiry_date", sa.Date()),
        sa.Column("notes", sa.Text()),
        sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_client_documents_client_id", "client_documents", ["client_id"])
    op.create_index(
        "uq_client_documents_current_personal", "client_documents",
        ["client_id", "document_type"], unique=True,
        postgresql_where=sa.text("is_current = true AND vehicle_id IS NULL"),
    )
    op.create_index(
        "uq_client_documents_current_vehicle", "client_documents",
        ["client_id", "vehicle_id", "document_type"], unique=True,
        postgresql_where=sa.text("is_current = true AND vehicle_id IS NOT NULL"),
    )

    bind = op.get_bind()
    clients = sa.table(
        "clients",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("passport_series", sa.String()),
        sa.column("passport_number", sa.String()),
        sa.column("passport_issue_date", sa.Date()),
        sa.column("passport_issued_by", sa.String()),
        sa.column("passport_department_code", sa.String()),
    )
    documents = sa.table(
        "client_documents",
        sa.column("id", postgresql.UUID(as_uuid=True)),
        sa.column("client_id", postgresql.UUID(as_uuid=True)),
        sa.column("document_type", sa.String()),
        sa.column("title", sa.String()),
        sa.column("series", sa.String()),
        sa.column("number", sa.String()),
        sa.column("department_code", sa.String()),
        sa.column("issued_by", sa.String()),
        sa.column("issue_date", sa.Date()),
        sa.column("is_current", sa.Boolean()),
    )
    existing = bind.execute(sa.select(clients).where(sa.or_(
        clients.c.passport_series.is_not(None),
        clients.c.passport_number.is_not(None),
        clients.c.passport_issue_date.is_not(None),
        clients.c.passport_issued_by.is_not(None),
        clients.c.passport_department_code.is_not(None),
    )))
    for row in existing.mappings():
        bind.execute(documents.insert().values(
            id=uuid4(), client_id=row["id"], document_type="passport",
            title="Паспорт гражданина", series=row["passport_series"],
            number=row["passport_number"], department_code=row["passport_department_code"],
            issued_by=row["passport_issued_by"], issue_date=row["passport_issue_date"],
            is_current=True,
        ))


def downgrade() -> None:
    op.drop_index("uq_client_documents_current_vehicle", table_name="client_documents")
    op.drop_index("uq_client_documents_current_personal", table_name="client_documents")
    op.drop_index("ix_client_documents_client_id", table_name="client_documents")
    op.drop_table("client_documents")
