"""Activity journal: a small audit trail that n8n and the owner can read.

Events are written inside the caller's transaction, so a rolled-back action leaves no trace. The journal is
opt-in for the owner: nothing is sent anywhere, the events just live in the CRM database.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActivityEvent

EVENT_LABELS = {
    "client.created": "Клиент создан",
    "request.created": "Заявка создана",
    "request.status_changed": "Статус заявки изменён",
    "policy.issued": "Полис выпущен",
    "policy.added": "Добавлен внешний полис",
    "policy.updated": "Полис изменён",
    "policy.deleted": "Полис удалён",
    "task.completed": "Задача завершена",
    "message.sent": "Сообщение клиенту",
}


def record_event(
    session: Session,
    kind: str,
    *,
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    client_id: UUID | None = None,
    request_id: UUID | None = None,
    title: str = "",
    payload: dict[str, Any] | None = None,
    source: str = "crm",
) -> ActivityEvent:
    event = ActivityEvent(
        kind=kind,
        entity_type=entity_type,
        entity_id=entity_id,
        client_id=client_id,
        request_id=request_id,
        title=(title or "")[:255],
        payload=payload,
        source=source,
    )
    session.add(event)
    return event


def list_events(
    session: Session,
    *,
    since: datetime | None = None,
    kind: str | None = None,
    client_id: UUID | None = None,
    limit: int = 100,
) -> list[ActivityEvent]:
    statement = select(ActivityEvent).order_by(ActivityEvent.created_at.desc(), ActivityEvent.id)
    if since is not None:
        statement = statement.where(ActivityEvent.created_at >= since)
    if kind:
        statement = statement.where(ActivityEvent.kind == kind)
    if client_id is not None:
        statement = statement.where(ActivityEvent.client_id == client_id)
    return list(session.scalars(statement.limit(min(max(limit, 1), 500))).all())


def serialize_event(event: ActivityEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "kind": event.kind,
        "kind_label": EVENT_LABELS.get(event.kind, event.kind),
        "entity_type": event.entity_type,
        "entity_id": str(event.entity_id) if event.entity_id else None,
        "client_id": str(event.client_id) if event.client_id else None,
        "request_id": str(event.request_id) if event.request_id else None,
        "title": event.title,
        "payload": event.payload,
        "source": event.source,
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }
