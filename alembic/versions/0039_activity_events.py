"""Journal of CRM events for n8n and the audit trail."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0039_activity_events"
down_revision = "0038_import_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "activity_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(60), nullable=False),
        sa.Column("entity_type", sa.String(30)),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True)),
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clients.id", ondelete="SET NULL"),
        ),
        sa.Column(
            "request_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("requests.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(255), nullable=False, server_default=sa.text("''")),
        sa.Column("payload", postgresql.JSONB()),
        sa.Column("source", sa.String(20), nullable=False, server_default=sa.text("'crm'")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_activity_events_created_at", "activity_events", ["created_at"])
    op.create_index("ix_activity_events_kind", "activity_events", ["kind"])
    op.create_index(
        "ix_activity_events_client_id", "activity_events", ["client_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_activity_events_client_id", table_name="activity_events")
    op.drop_index("ix_activity_events_kind", table_name="activity_events")
    op.drop_index("ix_activity_events_created_at", table_name="activity_events")
    op.drop_table("activity_events")
