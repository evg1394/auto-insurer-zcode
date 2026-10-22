"""Add issued insurance policy records, separate from quotes."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0026_issued_policies"
down_revision = "0025_calc_quotes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "issued_policies",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("requests.id", ondelete="SET NULL")),
        sa.Column("client_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("vehicle_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("vehicles.id", ondelete="SET NULL")),
        sa.Column("quote_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("insurance_quotes.id", ondelete="SET NULL")),
        sa.Column("insurer_name", sa.String(255), nullable=False),
        sa.Column("product_name", sa.String(255)),
        sa.Column("policy_number", sa.String(100), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="issued"),
        sa.Column("payment_status", sa.String(20), nullable=False, server_default="unpaid"),
        sa.Column("premium_amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False, server_default="RUB"),
        sa.Column("issued_at", sa.Date(), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint("insurer_name", "policy_number", name="uq_issued_policies_insurer_number"),
    )
    op.create_index("ix_issued_policies_request_id", "issued_policies", ["request_id"])
    op.create_index("ix_issued_policies_client_id", "issued_policies", ["client_id"])
    op.create_index("ix_issued_policies_effective_dates", "issued_policies", ["start_date", "end_date"])


def downgrade() -> None:
    op.drop_index("ix_issued_policies_effective_dates", table_name="issued_policies")
    op.drop_index("ix_issued_policies_client_id", table_name="issued_policies")
    op.drop_index("ix_issued_policies_request_id", table_name="issued_policies")
    op.drop_table("issued_policies")
