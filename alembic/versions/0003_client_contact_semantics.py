"""Extend client and contact semantics.

Revision ID: 0003_client_contact_semantics
Revises: 0002_clients
"""

import sqlalchemy as sa
from alembic import op

revision = "0003_client_contact_semantics"
down_revision = "0002_clients"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("gender", sa.String(length=20), nullable=True))
    op.add_column(
        "client_contacts",
        sa.Column("purpose", sa.String(length=20), nullable=True),
    )
    op.execute(
        "UPDATE client_contacts SET purpose = 'communication' WHERE purpose IS NULL"
    )
    op.alter_column(
        "client_contacts",
        "purpose",
        nullable=False,
        server_default="communication",
    )


def downgrade() -> None:
    op.drop_column("client_contacts", "purpose")
    op.drop_column("clients", "gender")
