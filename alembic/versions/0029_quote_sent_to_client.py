"""Record when an insurance quote was actually handed to the client."""

import sqlalchemy as sa
from alembic import op

revision = "0029_quote_sent_to_client"
down_revision = "0028_request_status_history"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "insurance_quotes", sa.Column("sent_to_client_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("insurance_quotes", "sent_to_client_at")
