"""Add passport details to clients.

Revision ID: 0018_client_passport
Revises: 0017_task_request_link
"""

import sqlalchemy as sa
from alembic import op

revision = "0018_client_passport"
down_revision = "0017_task_request_link"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("passport_series", sa.String(length=20)))
    op.add_column("clients", sa.Column("passport_number", sa.String(length=50)))
    op.add_column("clients", sa.Column("passport_issue_date", sa.Date()))
    op.add_column("clients", sa.Column("passport_issued_by", sa.String(length=255)))
    op.add_column("clients", sa.Column("passport_department_code", sa.String(length=20)))


def downgrade() -> None:
    op.drop_column("clients", "passport_department_code")
    op.drop_column("clients", "passport_issued_by")
    op.drop_column("clients", "passport_issue_date")
    op.drop_column("clients", "passport_number")
    op.drop_column("clients", "passport_series")
