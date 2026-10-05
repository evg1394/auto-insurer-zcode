"""Store vehicle document series and issue dates.

Revision ID: 0009_vehicle_document_details
Revises: 0008_vehicle_identifiers
"""

from alembic import op
import sqlalchemy as sa

revision = "0009_vehicle_document_details"
down_revision = "0008_vehicle_identifiers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("special_document_mode", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("vehicles", sa.Column("special_document_type", sa.String(length=20), nullable=True))
    op.add_column("vehicles", sa.Column("pts_series", sa.String(length=20), nullable=True))
    op.add_column("vehicles", sa.Column("pts_issue_date", sa.Date(), nullable=True))
    op.add_column("vehicles", sa.Column("sts_series", sa.String(length=20), nullable=True))
    op.add_column("vehicles", sa.Column("sts_issue_date", sa.Date(), nullable=True))
    op.alter_column("vehicles", "special_document_mode", server_default=None)


def downgrade() -> None:
    op.drop_column("vehicles", "sts_issue_date")
    op.drop_column("vehicles", "sts_series")
    op.drop_column("vehicles", "pts_issue_date")
    op.drop_column("vehicles", "pts_series")
    op.drop_column("vehicles", "special_document_type")
    op.drop_column("vehicles", "special_document_mode")
