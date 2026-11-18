"""Request statuses follow the agent's stage list: Черновик … Ожидает оплаты … Полис выпущен."""

from alembic import op

revision = "0035_request_stages"
down_revision = "0034_request_task_title"
branch_labels = None
depends_on = None

_UPGRADE_CASE = """
CASE {column}
    WHEN 'new' THEN 'draft'
    WHEN 'data_collection' THEN 'awaiting_documents'
    WHEN 'calculation' THEN 'calculating'
    WHEN 'offer_sent' THEN 'awaiting_payment'
    WHEN 'awaiting_decision' THEN 'awaiting_payment'
    WHEN 'issuance' THEN 'awaiting_payment'
    ELSE {column}
END
"""

_DOWNGRADE_CASE = """
CASE {column}
    WHEN 'draft' THEN 'new'
    WHEN 'calculating' THEN 'calculation'
    WHEN 'awaiting_documents' THEN 'data_collection'
    WHEN 'underwriting' THEN 'calculation'
    WHEN 'awaiting_payment' THEN 'awaiting_decision'
    ELSE {column}
END
"""


def _rewrite(case_template: str) -> None:
    for column in ("status", "from_status", "to_status"):
        table = "requests" if column == "status" else "request_status_history"
        op.execute(f"UPDATE {table} SET {column} = {case_template.format(column=column)}")


def upgrade() -> None:
    _rewrite(_UPGRADE_CASE)


def downgrade() -> None:
    _rewrite(_DOWNGRADE_CASE)
