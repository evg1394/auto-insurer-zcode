"""Link a renewal request to the policy it renews, instead of matching by title."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0048_renewal_parent_policy"
down_revision = "0047_client_objects"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "requests", sa.Column("parent_policy_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_requests_parent_policy_id",
        "requests",
        "issued_policies",
        ["parent_policy_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_requests_parent_policy_id", "requests", ["parent_policy_id"])


def downgrade() -> None:
    op.drop_index("ix_requests_parent_policy_id", table_name="requests")
    op.drop_constraint("fk_requests_parent_policy_id", "requests", type_="foreignkey")
    op.drop_column("requests", "parent_policy_id")
