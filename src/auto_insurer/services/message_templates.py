"""Message templates: reusable client texts with {{placeholders}}, rendered on this PC.

The CRM never sends anything by itself: it prepares the text, opens WhatsApp/Telegram with it and records the
fact that the agent handed the message to the client.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import quote
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from ..models import Client, InsuranceRequest, IssuedPolicy, MessageTemplate, SentMessage, Vehicle
from ..schemas import (
    ComposeMessageRequest,
    MessageTemplateCreate,
    MessageTemplateUpdate,
    SentMessageCreate,
)
from .activity import record_event
from .analytics import money
from .client_card import _vehicle_name
from .clients import client_display_name

PLACEHOLDER_PATTERN = re.compile(r"{{\s*([a-z_]+)\s*}}")
VARIABLES = (
    ("client_name", "ФИО клиента"),
    ("first_name", "Имя"),
    ("last_name", "Фамилия"),
    ("phone", "Телефон"),
    ("today", "Сегодняшняя дата"),
    ("insurer", "Страховая компания"),
    ("product", "Продукт"),
    ("policy_number", "Номер полиса"),
    ("premium", "Премия по полису"),
    ("policy_end_date", "Полис действует до"),
    ("vehicle", "Автомобиль"),
    ("request_title", "Название заявки"),
)
CHANNEL_LABELS = {
    "whatsapp": "WhatsApp",
    "telegram": "Telegram",
    "copy": "Копирование текста",
    "sms": "SMS",
}


@dataclass(frozen=True)
class ComposedMessage:
    template_name: str
    text: str
    client_name: str
    phone: str | None = None
    telegram_contact: str | None = None
    whatsapp_url: str | None = None
    telegram_url: str | None = None


@dataclass(frozen=True)
class SentMessageView:
    id: Any
    client_id: Any
    template_id: Any
    channel: str
    channel_label: str
    body: str
    template_name: str | None
    created_at: Any


def render_message(body: str, values: dict[str, str]) -> str:
    """Replace known placeholders; unknown ones stay visible so the agent notices them."""
    return PLACEHOLDER_PATTERN.sub(lambda match: values.get(match.group(1), match.group(0)), body)


def _date_text(value: date | None) -> str:
    return value.strftime("%d.%m.%Y") if value else ""


def _money_text(value: Decimal | None) -> str:
    return f"{money(value)} ₽" if value is not None else ""


def _phone_digits(value: str | None) -> str:
    digits = "".join(character for character in (value or "") if character.isdigit())
    if len(digits) == 11 and digits.startswith("8"):
        digits = "7" + digits[1:]
    if len(digits) == 10:
        digits = "7" + digits
    return digits


def _contact(client: Client, contact_type: str) -> str | None:
    for contact in client.contacts:
        if contact.contact_type == contact_type and contact.value:
            return contact.value.strip()
    return None


def whatsapp_url(phone: str | None, text: str) -> str | None:
    digits = _phone_digits(phone)
    if not digits:
        return None
    return f"https://wa.me/{digits}?text={quote(text)}"


def telegram_url(contact: str | None, text: str) -> str:
    """A username goes straight to the chat; without one Telegram opens with the text to pick a chat."""
    username = (contact or "").strip().removeprefix("https://t.me/").removeprefix("t.me/").lstrip("@")
    if username:
        return f"https://t.me/{username}?text={quote(text)}"
    return f"tg://msg?text={quote(text)}"


def _policy_value(session: Session, policy: IssuedPolicy) -> str:
    vehicle = session.get(Vehicle, policy.vehicle_id) if policy.vehicle_id else None
    return _vehicle_name(vehicle) if vehicle else ""


def message_values(
    session: Session,
    client: Client,
    *,
    policy: IssuedPolicy | None = None,
    request: InsuranceRequest | None = None,
) -> dict[str, str]:
    phone = _contact(client, "whatsapp") or _contact(client, "phone")
    values = {
        "client_name": client_display_name(client),
        "first_name": client.first_name or "",
        "last_name": client.last_name or "",
        "phone": phone or "",
        "today": _date_text(date.today()),
        "insurer": "",
        "product": "",
        "policy_number": "",
        "premium": "",
        "policy_end_date": "",
        "vehicle": "",
        "request_title": "",
    }
    if policy is not None:
        values.update(
            insurer=policy.insurer_name or "",
            product=policy.product_name or "",
            policy_number=policy.policy_number or "",
            premium=_money_text(policy.premium_amount),
            policy_end_date=_date_text(policy.end_date),
            vehicle=_policy_value(session, policy),
        )
    if request is not None:
        values["request_title"] = request.title
    return values


def _find_policy(session: Session, client_id: UUID, policy_id: UUID) -> IssuedPolicy | None:
    return session.scalar(
        select(IssuedPolicy).where(IssuedPolicy.id == policy_id, IssuedPolicy.client_id == client_id)
    )


def _find_request(session: Session, client_id: UUID, request_id: UUID) -> InsuranceRequest | None:
    return session.scalar(
        select(InsuranceRequest).where(
            InsuranceRequest.id == request_id, InsuranceRequest.client_id == client_id
        )
    )


def compose_message(
    session: Session, client_id: UUID, data: ComposeMessageRequest
) -> ComposedMessage | None:
    client = session.scalar(select(Client).where(Client.id == client_id, Client.archived_at.is_(None)))
    template = session.get(MessageTemplate, data.template_id)
    if client is None or template is None:
        return None
    policy = _find_policy(session, client_id, data.policy_id) if data.policy_id else None
    request = _find_request(session, client_id, data.request_id) if data.request_id else None
    if data.policy_id and policy is None:
        return None
    if data.request_id and request is None:
        return None
    values = message_values(session, client, policy=policy, request=request)
    text = render_message(template.body, values)
    phone = _contact(client, "whatsapp") or _contact(client, "phone")
    telegram = _contact(client, "telegram")
    return ComposedMessage(
        template_name=template.name,
        text=text,
        client_name=values["client_name"],
        phone=phone,
        telegram_contact=telegram,
        whatsapp_url=whatsapp_url(phone, text),
        telegram_url=telegram_url(telegram, text),
    )


def list_templates(session: Session) -> list[MessageTemplate]:
    return list(session.scalars(select(MessageTemplate).order_by(MessageTemplate.name)).all())


def get_template(session: Session, template_id: UUID) -> MessageTemplate | None:
    return session.get(MessageTemplate, template_id)


def create_template(session: Session, data: MessageTemplateCreate) -> MessageTemplate:
    template = MessageTemplate(name=data.name, body=data.body)
    session.add(template)
    session.commit()
    session.refresh(template)
    return template


def update_template(
    session: Session, template_id: UUID, data: MessageTemplateUpdate
) -> MessageTemplate | None:
    template = get_template(session, template_id)
    if template is None:
        return None
    if data.name is not None:
        template.name = data.name
    if data.body is not None:
        template.body = data.body
    session.commit()
    session.refresh(template)
    return template


def delete_template(session: Session, template_id: UUID) -> bool:
    template = get_template(session, template_id)
    if template is None:
        return False
    session.delete(template)
    session.commit()
    return True


def _sent_message_view(message: SentMessage) -> SentMessageView:
    return SentMessageView(
        id=message.id,
        client_id=message.client_id,
        template_id=message.template_id,
        channel=message.channel,
        channel_label=CHANNEL_LABELS.get(message.channel, message.channel),
        body=message.body,
        template_name=message.template.name if message.template else None,
        created_at=message.created_at,
    )


def log_sent_message(
    session: Session, client_id: UUID, data: SentMessageCreate
) -> SentMessageView | None:
    client = session.scalar(select(Client).where(Client.id == client_id, Client.archived_at.is_(None)))
    if client is None:
        return None
    message = SentMessage(
        client_id=client_id, template_id=data.template_id, channel=data.channel, body=data.body
    )
    session.add(message)
    session.flush()
    record_event(
        session, "message.sent",
        entity_type="message", entity_id=message.id, client_id=client_id,
        title=f"{CHANNEL_LABELS.get(data.channel, data.channel)}: {client_display_name(client)}",
        payload={
            "channel": data.channel,
            "template_id": str(data.template_id) if data.template_id else None,
        },
    )
    session.commit()
    session.refresh(message)
    message = session.scalar(
        select(SentMessage)
        .options(joinedload(SentMessage.template))
        .where(SentMessage.id == message.id)
    )
    return _sent_message_view(message)


def list_sent_messages(session: Session, client_id: UUID, limit: int = 20) -> list[SentMessage]:
    return list(session.scalars(
        select(SentMessage)
        .options(joinedload(SentMessage.template))
        .where(SentMessage.client_id == client_id)
        .order_by(SentMessage.created_at.desc())
        .limit(limit)
    ).all())
