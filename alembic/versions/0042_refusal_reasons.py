"""Refusal reasons: why requests end as «Отклонена» / «Отменена», and the reason on the request."""

from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0042_refusal_reasons"
down_revision = "0041_policy_source"
branch_labels = None
depends_on = None

_DEFAULTS = (
    ("6f1b1a10-0001-4a01-9a01-000000000001", "Слишком дорого", 10),
    ("6f1b1a10-0001-4a01-9a01-000000000002", "Выбрал другую компанию", 20),
    ("6f1b1a10-0001-4a01-9a01-000000000003", "Передумал страховаться", 30),
    ("6f1b1a10-0001-4a01-9a01-000000000004", "Не подошли условия", 40),
    ("6f1b1a10-0001-4a01-9a01-000000000005", "Отказ страховой", 50),
    ("6f1b1a10-0001-4a01-9a01-000000000006", "Другое", 60),
)


def upgrade() -> None:
    reasons = op.create_table(
        "refusal_reasons",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("label", sa.String(120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default=sa.text("0")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.UniqueConstraint("label", name="uq_refusal_reasons_label"),
    )
    op.add_column("requests", sa.Column("refusal_reason_id", postgresql.UUID(as_uuid=True)))
    op.create_foreign_key(
        "fk_requests_refusal_reason",
        "requests",
        "refusal_reasons",
        ["refusal_reason_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.add_column("requests", sa.Column("refusal_comment", sa.Text()))
    op.bulk_insert(
        reasons,
        [
            {"id": UUID(reason_id), "label": label, "sort_order": order}
            for reason_id, label, order in _DEFAULTS
        ],
    )


def downgrade() -> None:
    op.drop_constraint("fk_requests_refusal_reason", "requests", type_="foreignkey")
    op.drop_column("requests", "refusal_comment")
    op.drop_column("requests", "refusal_reason_id")
    op.drop_table("refusal_reasons")
