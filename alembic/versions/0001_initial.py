"""Initial CRM database marker.

Revision ID: 0001_initial
Revises:
Create Date: 2026-10-04
"""

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "app_meta",
        sa.Column("key", sa.String(length=100), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
    )
    op.execute(
        sa.text(
            "INSERT INTO app_meta (key, value) VALUES (:key, :value)"
        ).bindparams(key="schema_version", value="1")
    )


def downgrade() -> None:
    op.drop_table("app_meta")
