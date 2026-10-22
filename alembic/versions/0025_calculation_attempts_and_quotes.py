"""Add provider-neutral calculation attempts and insurance quotes."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0025_calc_quotes"
down_revision = "0024_request_document_selections"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "calculation_attempts",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("snapshot_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("request_data_snapshots.id", ondelete="SET NULL")),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("provider_code", sa.String(100), nullable=False, server_default="manual"),
        sa.Column("provider_type", sa.String(30), nullable=False, server_default="manual"),
        sa.Column("status", sa.String(30), nullable=False, server_default="pending"),
        sa.Column("request_snapshot_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result_metadata_json", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("error_code", sa.String(100)),
        sa.Column("error_message", sa.Text()),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("request_id", "sequence", name="uq_calculation_attempts_request_sequence"),
    )
    op.create_index("ix_calculation_attempts_request_id", "calculation_attempts", ["request_id"])
    op.create_table(
        "insurance_quotes",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("requests.id", ondelete="CASCADE"), nullable=False),
        sa.Column("calculation_attempt_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("calculation_attempts.id", ondelete="CASCADE"), nullable=False),
        sa.Column("insurer_code", sa.String(100)),
        sa.Column("insurer_name", sa.String(255), nullable=False),
        sa.Column("product_name", sa.String(255)),
        sa.Column("external_quote_id", sa.String(255)),
        sa.Column("premium_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RUB"),
        sa.Column("status", sa.String(30), nullable=False, server_default="offered"),
        sa.Column("valid_until", sa.DateTime(timezone=True)),
        sa.Column("details_json", postgresql.JSONB(astext_type=sa.Text())),
        sa.Column("refusal_reason", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_insurance_quotes_attempt_id", "insurance_quotes", ["calculation_attempt_id"])
    op.create_index("ix_insurance_quotes_request_id", "insurance_quotes", ["request_id"])


def downgrade() -> None:
    op.drop_index("ix_insurance_quotes_request_id", table_name="insurance_quotes")
    op.drop_index("ix_insurance_quotes_attempt_id", table_name="insurance_quotes")
    op.drop_table("insurance_quotes")
    op.drop_index("ix_calculation_attempts_request_id", table_name="calculation_attempts")
    op.drop_table("calculation_attempts")