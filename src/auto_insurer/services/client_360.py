"""Customer 360°: the client's whole picture on one page.

Left: static profile and objects. Centre: policies, the next step and the activity timeline. Right: coverage,
active quotes and quick actions. The page is read-only; «Изменить» opens the existing full client dialog.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import InsuranceQuote, InsuranceRequest
from ..schemas import InsuranceRequestRead
from .analytics import money
from .client_addresses import list_client_addresses
from .client_card import list_client_history, list_client_policies
from .client_documents import list_client_documents
from .client_notes import list_client_notes
from .client_objects import list_client_objects
from .clients import client_display_name, get_client
from .deals import parse_deal_amount
from .driver_licenses import list_driver_licenses
from .message_templates import list_sent_messages
from .request_statuses import STATUS_LABELS
from .requests import list_requests
from .tasks import list_tasks
from .vehicles import list_client_vehicles

CLIENT_TYPE_LABELS = {"person": "Физическое лицо", "organization": "Юридическое лицо"}
DOCUMENT_TYPE_LABELS = {
    "vehicle_registration_certificate": "СТС",
    "vehicle_passport": "ПТС",
    "electronic_vehicle_passport": "ЭПТС",
    "insurance_policy": "Страховой полис",
    "mortgage_document": "Документ по ипотеке",
    "credit_agreement": "Кредитный договор",
    "egrn_extract": "Выписка ЕГРН",
    "other": "Другой документ",
}
POLICY_STATUS_LABELS = {
    "issued": "Выдан",
    "active": "Действует",
    "expired": "Истёк",
    "cancelled": "Аннулирован",
}
COVERAGE = (
    ("osago", "ОСАГО"),
    ("kasko", "КАСКО"),
    ("mortgage", "Ипотека"),
    ("property", "Имущество"),
    ("dms", "ДМС"),
    ("accident", "Несчастный случай"),
)
TIMELINE_GROUPS = {
    "request": "request",
    "status": "request",
    "quote": "request",
    "policy": "policy",
    "task": "task",
    "document": "document",
    "note": "note",
    "message": "message",
}
TIMELINE_FILTERS = (
    ("all", "Все"),
    ("request", "Заявки"),
    ("policy", "Полисы"),
    ("task", "Задачи"),
    ("document", "Документы"),
    ("note", "Заметки"),
    ("message", "Сообщения"),
)


@dataclass(frozen=True)
class PolicyTile:
    id: Any
    insurer_name: str
    product_name: str | None
    policy_number: str | None
    status: str
    status_label: str
    payment_status: str
    start_date: date
    end_date: date
    premium_amount: Decimal
    commission_amount: Decimal | None
    premium_text: str
    commission_text: str | None
    vehicle_name: str | None
    days_left: int
    progress: int
    tone: str
    request_id: Any
    source: str = "crm"


@dataclass(frozen=True)
class TimelineEvent:
    when: date | None
    kind: str
    kind_label: str
    title: str
    url: str | None = None


@dataclass(frozen=True)
class CoverageItem:
    label: str
    has: bool


@dataclass(frozen=True)
class QuoteRow:
    insurer_name: str
    product_name: str | None
    premium_text: str
    status: str
    status_label: str
    request_id: Any
    created_at: Any = None


@dataclass
class ClientOverview:
    client: Any
    name: str
    client_type_label: str
    contacts: list[Any]
    primary_phone: str | None
    addresses: list[Any]
    licenses: list[Any]
    vehicles: list[Any]
    documents: list[Any]
    document_labels: dict[str, str]
    policies_active: list[PolicyTile]
    policies_archive: list[PolicyTile]
    tasks: list[dict]
    requests: list[InsuranceRequestRead]
    timeline: list[TimelineEvent]
    coverage: list[CoverageItem]
    quotes: list[QuoteRow]
    premium_text: str
    commission_text: str
    active_policies_count: int
    open_tasks_count: int
    next_step: dict | None
    next_step_days: int | None
    notes: list[Any] = field(default_factory=list)
    deals: list[dict[str, object]] = field(default_factory=list)
    objects: list[Any] = field(default_factory=list)
    today: date = field(default_factory=date.today)

    @property
    def edit_url(self) -> str:
        return f"/clients?open={self.client.id}&edit=1"

    @property
    def whatsapp_url(self) -> str | None:
        if not self.primary_phone:
            return None
        digits = "".join(ch for ch in self.primary_phone if ch.isdigit())
        if digits.startswith("8"):
            digits = "7" + digits[1:]
        return f"https://wa.me/{digits}" if digits else None


def _client_name(client: Any) -> str:
    return client_display_name(client)


def _policy_tiles(policies: list[Any], today: date) -> tuple[list[PolicyTile], list[PolicyTile]]:
    active: list[PolicyTile] = []
    archive: list[PolicyTile] = []
    for policy in policies:
        total = max((policy.end_date - policy.start_date).days, 1)
        elapsed = (today - policy.start_date).days
        progress = max(0, min(100, round(elapsed / total * 100)))
        if policy.status in {"issued", "active"} and policy.days_left >= 0:
            tone = "danger" if policy.days_left <= 14 else "warn" if policy.days_left <= 45 else "ok"
            active.append(
                PolicyTile(
                    id=policy.id, insurer_name=policy.insurer_name,
                    product_name=policy.product_name, policy_number=policy.policy_number,
                    status=policy.status, status_label=POLICY_STATUS_LABELS.get(policy.status, policy.status),
                    source=getattr(policy, "source", "crm"),
                    payment_status=policy.payment_status,
                    start_date=policy.start_date, end_date=policy.end_date,
                    premium_amount=policy.premium_amount,
                    commission_amount=policy.commission_amount,
                    premium_text=money(policy.premium_amount),
                    commission_text=money(policy.commission_amount) if policy.commission_amount is not None else None,
                    vehicle_name=policy.vehicle_name, days_left=policy.days_left,
                    progress=progress, tone=tone, request_id=policy.request_id,
                )
            )
        else:
            archive.append(
                PolicyTile(
                    id=policy.id, insurer_name=policy.insurer_name,
                    product_name=policy.product_name, policy_number=policy.policy_number,
                    status=policy.status, status_label=POLICY_STATUS_LABELS.get(policy.status, policy.status),
                    source=getattr(policy, "source", "crm"),
                    payment_status=policy.payment_status,
                    start_date=policy.start_date, end_date=policy.end_date,
                    premium_amount=policy.premium_amount,
                    commission_amount=policy.commission_amount,
                    premium_text=money(policy.premium_amount),
                    commission_text=money(policy.commission_amount) if policy.commission_amount is not None else None,
                    vehicle_name=policy.vehicle_name, days_left=policy.days_left,
                    progress=progress, tone="muted", request_id=policy.request_id,
                )
            )
    active.sort(key=lambda item: item.days_left)
    return active, archive


def _coverage(requests: list[InsuranceRequestRead], policies: list[Any]) -> list[CoverageItem]:
    types = {request.id: request.insurance_type for request in requests}
    policies_by_request = {
        policy.request_id: types.get(policy.request_id)
        for policy in policies
        if policy.status in {"issued", "active"}
    }
    present = {insurance_type for insurance_type in policies_by_request.values() if insurance_type}
    return [CoverageItem(label=label, has=code in present) for code, label in COVERAGE]


def _timeline(
    client_id: Any,
    requests: list[InsuranceRequestRead],
    policies: list[Any],
    tasks: list[dict],
    documents: list[Any],
    history: list[Any],
    quotes: list[Any],
    notes: list[Any] = (),
    messages: list[Any] = (),
) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []
    request_url = lambda request_id: f"/requests/{request_id}"
    for request in requests:
        events.append(
            TimelineEvent(
                when=request.created_at.date() if request.created_at else None,
                kind="request", kind_label="Заявка", title=request.title,
                url=request_url(request.id),
            )
        )
    for entry in history:
        events.append(
            TimelineEvent(
                when=entry.changed_at.date() if entry.changed_at else None,
                kind="status", kind_label="Статус",
                title=(
                    f"{entry.request_title}: "
                    f"{STATUS_LABELS.get(entry.from_status or '', '—')} → "
                    f"{STATUS_LABELS.get(entry.to_status, entry.to_status)}"
                ),
                url=request_url(entry.request_id),
            )
        )
    for policy in policies:
        events.append(
            TimelineEvent(
                when=policy.issued_at,
                kind="policy",
                kind_label="Внешний полис" if getattr(policy, "source", "crm") == "external" else "Полис",
                title=f"{policy.insurer_name} · {policy.product_name or 'полис'} · {money(policy.premium_amount)} ₽",
                url=request_url(policy.request_id) if policy.request_id else None,
            )
        )
    for task in tasks:
        when = task.get("completed_at") or task.get("created_at")
        events.append(
            TimelineEvent(
                when=when.date() if when else None,
                kind="task", kind_label="Задача", title=task["title"],
                url="/tasks",
            )
        )
    for document in documents:
        events.append(
            TimelineEvent(
                when=document.created_at.date() if document.created_at else None,
                kind="document", kind_label="Документ",
                title=f"{DOCUMENT_TYPE_LABELS.get(document.document_type, document.document_type)}: {document.title}",
            )
        )
    for quote in quotes:
        premium_text = getattr(quote, "premium_text", None) or money(
            getattr(quote, "premium_amount", 0)
        )
        events.append(
            TimelineEvent(
                when=quote.created_at.date() if quote.created_at else None,
                kind="quote", kind_label="Расчёт",
                title=f"{quote.insurer_name} · {premium_text} ₽",
                url=request_url(quote.request_id),
            )
        )
    for note in notes:
        events.append(
            TimelineEvent(
                when=note.created_at.date() if note.created_at else None,
                kind="note", kind_label="Заметка",
                title=_note_preview(note.body),
            )
        )
    for message in messages:
        channel = {"whatsapp": "WhatsApp", "telegram": "Telegram", "sms": "SMS"}.get(
            message.channel, "Сообщение"
        )
        events.append(
            TimelineEvent(
                when=message.created_at.date() if message.created_at else None,
                kind="message", kind_label="Сообщение",
                title=f"{channel}: {_note_preview(message.body, 80)}",
            )
        )
    events.sort(key=lambda item: (item.when or date.min), reverse=True)
    return events[:25]


def _note_preview(body: str, limit: int = 90) -> str:
    text = " ".join((body or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _quotes(session: Session, client_id: Any) -> list[QuoteRow]:
    rows = session.scalars(
        select(InsuranceQuote)
        .join(InsuranceRequest, InsuranceRequest.id == InsuranceQuote.request_id)
        .where(
            InsuranceRequest.client_id == client_id,
            InsuranceQuote.status.in_(("offered", "selected")),
        )
        .order_by(InsuranceQuote.created_at.desc())
        .limit(10)
    ).all()
    labels = {"offered": "Предложено", "selected": "Выбрано"}
    return [
        QuoteRow(
            insurer_name=quote.insurer_name,
            product_name=quote.product_name,
            premium_text=money(quote.premium_amount),
            status=quote.status,
            status_label=labels.get(quote.status, quote.status),
            request_id=quote.request_id,
            created_at=quote.created_at,
        )
        for quote in rows
    ]


def client_overview(
    session: Session, client_id: Any, *, today: date | None = None
) -> ClientOverview | None:
    reference = today or date.today()
    client = get_client(session, client_id)
    if client is None:
        return None
    policies = list_client_policies(session, client_id, today=reference) or []
    active, archive = _policy_tiles(policies, reference)
    requests = list_requests(session, client_id=client_id, limit=100)
    deals = [
        {
            "title": request.title,
            "status": request.status,
            "date": request.start_date,
            "amount_text": (
                money(amount) if (amount := parse_deal_amount(request.comment)) is not None else None
            ),
        }
        for request in requests
        if request.source == "other"
    ]
    tasks = list_tasks(session, client_id=client_id, statuses=["open", "in_progress"], limit=100)
    documents = list_client_documents(session, client_id)
    history = list_client_history(session, client_id, limit=25) or []
    quotes = _quotes(session, client_id)
    notes = list_client_notes(session, client_id)
    messages = list_sent_messages(session, client_id)
    contacts = list(client.contacts)
    phones = [contact for contact in contacts if contact.contact_type == "phone"]
    primary_phone = next((contact.value for contact in phones if contact.is_primary), None)
    if primary_phone is None and phones:
        primary_phone = phones[0].value
    next_step = tasks[0] if tasks else None
    return ClientOverview(
        client=client,
        name=_client_name(client),
        client_type_label=CLIENT_TYPE_LABELS.get(client.client_type, client.client_type),
        contacts=contacts,
        primary_phone=primary_phone,
        addresses=list_client_addresses(session, client_id),
        licenses=list_driver_licenses(session, client_id),
        vehicles=list_client_vehicles(session, client_id, include_related=False),
        objects=list_client_objects(session, client_id),
        documents=documents,
        document_labels=DOCUMENT_TYPE_LABELS,
        policies_active=active,
        policies_archive=archive,
        tasks=tasks,
        requests=requests,
        timeline=_timeline(
            client_id, requests, policies, tasks, documents, history, quotes, notes, messages
        ),
        coverage=_coverage(requests, policies),
        quotes=quotes,
        premium_text=money(
            sum(
                (item.premium_amount for item in active if item.source != "external"),
                Decimal(0),
            )
        ),
        commission_text=money(
            sum(
                (
                    item.commission_amount
                    for item in active
                    if item.commission_amount is not None and item.source != "external"
                ),
                Decimal(0),
            )
        ),
        active_policies_count=len(active),
        open_tasks_count=len(tasks),
        next_step=next_step,
        next_step_days=(next_step["due_date"] - reference).days if next_step else None,
        notes=notes,
        deals=deals,
        today=reference,
    )
