"""Track quotes rejected automatically when another quote was selected."""
import sqlalchemy as sa
from alembic import op

revision = "0004_quote_auto_rejected"
down_revision = "0003_backfill_policy_vehicles"
branch_labels = None
depends_on = None


def _has_column(table: str, column: str) -> bool:
    inspector = sa.inspect(op.get_bind())
    return column in {item["name"] for item in inspector.get_columns(table)}


def upgrade() -> None:
    if not _has_column("insurance_quotes", "auto_rejected"):
        with op.batch_alter_table("insurance_quotes") as batch:
            batch.add_column(
                sa.Column(
                    "auto_rejected", sa.Boolean(), nullable=False,
                    server_default=sa.text("false"),
                )
            )
    op.execute(
        """
        UPDATE insurance_quotes
        SET auto_rejected = 1
        WHERE status = 'rejected'
          AND auto_rejected = 0
          AND refusal_reason = 'Другое предложение выбрано'
        """
    )


def downgrade() -> None:
    if _has_column("insurance_quotes", "auto_rejected"):
        with op.batch_alter_table("insurance_quotes") as batch:
            batch.drop_column("auto_rejected")
