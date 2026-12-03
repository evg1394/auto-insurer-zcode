"""Trash for deleted tasks and policies: the payload is enough to recreate the row."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Client,
    DeletedItem,
    InsuranceQuote,
    InsuranceRequest,
    IssuedPolicy,
    Task,
    Vehicle,
)

ENTITY_LABELS = {"task": "Задача", "policy": "Полис"}


def _iso(value) -> str | None:
    if value is None:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else str(value)


def task_payload(task: Task) -> dict:
    return {
        "client_id": _iso(task.client_id),
        "request_id": _iso(task.request_id),
        "policy_id": _iso(getattr(task, "policy_id", None)),
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "task_type": task.task_type,
        "start_date": _iso(task.start_date),
        "due_date": _iso(task.due_date),
        "base_start_date": _iso(task.base_start_date),
        "base_due_date": _iso(task.base_due_date),
        "recurrence": task.recurrence,
        "recurrence_years": task.recurrence_years,
        "schedule_manually_edited": task.schedule_manually_edited,
        "completed_at": _iso(task.completed_at),
    }


def policy_payload(policy: IssuedPolicy) -> dict:
    return {
        "client_id": _iso(policy.client_id),
        "request_id": _iso(policy.request_id),
        "vehicle_id": _iso(policy.vehicle_id),
        "quote_id": _iso(policy.quote_id),
        "insurer_name": policy.insurer_name,
        "product_name": policy.product_name,
        "policy_number": policy.policy_number,
        "status": policy.status,
        "payment_status": policy.payment_status,
        "source": policy.source,
        "premium_amount": str(policy.premium_amount),
        "commission_amount": (
            str(policy.commission_amount) if policy.commission_amount is not None else None
        ),
        "currency": policy.currency,
        "issued_at": _iso(policy.issued_at),
        "start_date": _iso(policy.start_date),
        "end_date": _iso(policy.end_date),
        "notes": policy.notes,
    }


def store_deleted(session: Session, entity_type: str, entity_id: UUID, title: str, payload: dict) -> None:
    session.add(
        DeletedItem(
            entity_type=entity_type,
            entity_id=entity_id,
            title=title,
            payload=payload,
        )
    )


def list_deleted(session: Session, limit: int = 100) -> list[DeletedItem]:
    statement = (
        select(DeletedItem).order_by(DeletedItem.deleted_at.desc()).limit(limit)
    )
    return list(session.scalars(statement).all())


def _uuid(value) -> UUID | None:
    return UUID(str(value)) if value else None


def _existing_id(session: Session, model, value) -> UUID | None:
    identifier = _uuid(value)
    if identifier is None:
        return None
    return identifier if session.get(model, identifier) is not None else None


def _restore_task(session: Session, item: DeletedItem) -> None:
    if session.get(Task, item.entity_id) is not None:
        raise ValueError("Задача уже существует.")
    data = item.payload
    task = Task(
        id=item.entity_id,
        client_id=_existing_id(session, Client, data.get("client_id")),
        request_id=_existing_id(session, InsuranceRequest, data.get("request_id")),
        policy_id=_existing_id(session, IssuedPolicy, data.get("policy_id")),
        title=data["title"],
        description=data.get("description"),
        status=data.get("status", "open"),
        task_type=data.get("task_type", "general"),
        start_date=date.fromisoformat(data["start_date"]),
        due_date=date.fromisoformat(data["due_date"]),
        base_start_date=date.fromisoformat(data["base_start_date"]),
        base_due_date=date.fromisoformat(data["base_due_date"]),
        recurrence=data.get("recurrence", "none"),
        recurrence_years=data.get("recurrence_years", 1),
        schedule_manually_edited=data.get("schedule_manually_edited", False),
        completed_at=(
            datetime.fromisoformat(data["completed_at"]) if data.get("completed_at") else None
        ),
    )
    session.add(task)


def _restore_policy(session: Session, item: DeletedItem) -> None:
    if session.get(IssuedPolicy, item.entity_id) is not None:
        raise ValueError("Полис уже существует.")
    data = item.payload
    client_id = _existing_id(session, Client, data.get("client_id"))
    if client_id is None:
        raise ValueError("Клиент этого полиса уже удалён — восстановить полис нельзя.")
    if data.get("policy_number"):
        duplicate = session.scalar(
            select(IssuedPolicy).where(
                IssuedPolicy.insurer_name == data["insurer_name"],
                IssuedPolicy.policy_number == data["policy_number"],
            )
        )
        if duplicate is not None:
            raise ValueError("Полис с таким номером уже существует.")
    policy = IssuedPolicy(
        id=item.entity_id,
        client_id=client_id,
        request_id=_existing_id(session, InsuranceRequest, data.get("request_id")),
        vehicle_id=_existing_id(session, Vehicle, data.get("vehicle_id")),
        quote_id=_existing_id(session, InsuranceQuote, data.get("quote_id")),
        insurer_name=data["insurer_name"],
        product_name=data.get("product_name"),
        policy_number=data.get("policy_number"),
        status=data.get("status", "issued"),
        payment_status=data.get("payment_status", "unpaid"),
        source=data.get("source", "crm"),
        premium_amount=Decimal(str(data["premium_amount"])),
        commission_amount=(
            Decimal(str(data["commission_amount"]))
            if data.get("commission_amount") is not None
            else None
        ),
        currency=data.get("currency", "RUB"),
        issued_at=date.fromisoformat(data["issued_at"]),
        start_date=date.fromisoformat(data["start_date"]),
        end_date=date.fromisoformat(data["end_date"]),
        notes=data.get("notes"),
    )
    session.add(policy)


def restore_item(session: Session, item_id: UUID) -> str | None:
    item = session.get(DeletedItem, item_id)
    if item is None:
        return None
    if item.entity_type == "task":
        _restore_task(session, item)
    elif item.entity_type == "policy":
        _restore_policy(session, item)
    else:
        raise ValueError("Неизвестный тип записи в корзине.")
    entity_type = item.entity_type
    session.delete(item)
    session.commit()
    return entity_type


def purge_item(session: Session, item_id: UUID) -> bool:
    item = session.get(DeletedItem, item_id)
    if item is None:
        return False
    session.delete(item)
    session.commit()
    return True
