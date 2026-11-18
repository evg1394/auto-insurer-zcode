"""Message templates with placeholders and a log of messages handed to the client."""

from uuid import UUID

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0037_message_templates"
down_revision = "0036_client_notes"
branch_labels = None
depends_on = None

_DEFAULT_TEMPLATES = (
    (
        "18f0b1f2-2a1c-4f1e-9d2b-6a1f0c3e5a01",
        "Продление полиса",
        (
            "Здравствуйте, {{client_name}}!\n\nНапоминаю: полис {{insurer}} "
            "({{product}}) заканчивается {{policy_end_date}}. "
            "Продлим? Могу подобрать условия заранее."
        ),
    ),
    (
        "18f0b1f2-2a1c-4f1e-9d2b-6a1f0c3e5a02",
        "Запрос документов",
        (
            "Здравствуйте, {{client_name}}!\n\nДля расчёта по заявке «{{request_title}}» "
            "нужны документы: паспорт, СТС и водительское удостоверение. "
            "Пришлите, пожалуйста, фото."
        ),
    ),
    (
        "18f0b1f2-2a1c-4f1e-9d2b-6a1f0c3e5a03",
        "Оплата полиса",
        (
            "Здравствуйте, {{client_name}}!\n\nПолис {{insurer}} ({{product}}) "
            "№ {{policy_number}} готов к оплате: {{premium}}. "
            "После оплаты сразу пришлю полис."
        ),
    ),
)


def upgrade() -> None:
    templates = op.create_table(
        "message_templates",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_table(
        "sent_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "client_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("clients.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "template_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("message_templates.id", ondelete="SET NULL"),
        ),
        sa.Column("channel", sa.String(20), nullable=False, server_default=sa.text("'copy'")),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_sent_messages_client_id", "sent_messages", ["client_id", "created_at"])
    op.create_index("ix_sent_messages_template_id", "sent_messages", ["template_id"])
    op.bulk_insert(
        templates,
        [
            {"id": UUID(template_id), "name": name, "body": body}
            for template_id, name, body in _DEFAULT_TEMPLATES
        ],
    )


def downgrade() -> None:
    op.drop_index("ix_sent_messages_template_id", table_name="sent_messages")
    op.drop_index("ix_sent_messages_client_id", table_name="sent_messages")
    op.drop_table("sent_messages")
    op.drop_table("message_templates")
