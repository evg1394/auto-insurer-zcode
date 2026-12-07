"""Client legal-entity fields: legal form, ИП flag and СНИЛС."""

import sqlalchemy as sa
from alembic import op

revision = "0046_client_legal_fields"
down_revision = "0045_deleted_items"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("clients", sa.Column("legal_form", sa.String(50), nullable=True))
    op.add_column(
        "clients",
        sa.Column(
            "is_sole_proprietor",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    op.add_column("clients", sa.Column("snils", sa.String(20), nullable=True))
    op.execute("UPDATE clients SET client_type = 'organization' WHERE client_type = 'company'")
    op.execute("UPDATE clients SET client_type = 'person' WHERE client_type = 'individual'")


def downgrade() -> None:
    op.drop_column("clients", "snils")
    op.drop_column("clients", "is_sole_proprietor")
    op.drop_column("clients", "legal_form")
