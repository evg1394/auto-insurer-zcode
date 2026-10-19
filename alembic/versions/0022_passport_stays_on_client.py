"""Remove passport records from the reusable document registry.

Revision ID: 0022_passport_stays_on_client
Revises: 0021_client_documents
"""
import sqlalchemy as sa
from alembic import op

revision = "0022_passport_stays_on_client"
down_revision = "0021_client_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(sa.text("DELETE FROM client_documents WHERE document_type = 'passport'"))


def downgrade() -> None:
    # Passport records are intentionally not restored: the Client row remains
    # the single source of truth, and deleted history cannot be reconstructed.
    pass
