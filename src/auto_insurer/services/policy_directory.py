"""The «Полисы» page: every issued policy in one filterable list.

The client card shows one client's policies; the request shows one request's. An agent also needs the
whole portfolio in one place: which insurer, what is still active, what ends soon. That is this module.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest, IssuedPolicy, Vehicle
from .analytics import money

ACTIVE_POLICY_STATUSES = ("issued", "active")
POLICY_STATUS_LABELS = {
    "issued": "Выдан",
    "active": "Действует",
    "expired": "Истёк",
    "cancelled": "Аннулирован",
}
PAYMENT_STATUS_LABELS = {
    "unpaid": "Не оплачен",
    "partial": "Частично",
    "paid": "Оплачен",
    "refunded": "Возврат",
}
EXPIRY_OPTIONS = (
    ("all", "Все сроки"),
    ("active", "Действуют сейчас"),
    ("expiring", "Истекают в ближайшие 30 дней"),
    ("expired", "Уже истекли"),
)
EXPIRY_LABELS = dict(EXPIRY_OPTIONS)
EXPIRING_DAYS = 30
DEFAULT_LIMIT = 500


@dataclass(frozen=True)
class PolicyFilter:
    q: str = ""
    insurer: str = ""
    status: str = ""
    payment: str = ""
    expiry: str = "all"
    end_before: date | None = None

    @classmethod
    def from_query(
        cls,
        q: str = "",
        insurer: str = "",
        status: str = "",
        payment: str = "",
        expiry: str = "all",
        end_before: str = "",
    ) -> PolicyFilter:
        """Turn raw query-string values into a filter, ignoring anything the selects do not offer."""
        return cls(
            q=" ".join(q.split())[:120],
            insurer=insurer.strip()[:255],
            status=status if status in POLICY_STATUS_LABELS else "",
            payment=payment if payment in PAYMENT_STATUS_LABELS else "",
            expiry=expiry if expiry in EXPIRY_LABELS else "all",
            end_before=parse_date(end_before),
        )


def parse_date(value: str | None) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value.strip())
    except (TypeError, ValueError):
        return None


@dataclass(frozen=True)
class PolicyRow:
    id: Any
    client_id: Any
    request_id: Any
    client_name: str
    request_title: str | None
    insurer_name: str
    product_name: str | None
    policy_number: str | None
    status: str
    payment_status: str
    premium_amount: Decimal
    commission_amount: Decimal | None
    start_date: date
    end_date: date
    issued_at: date
    vehicle_name: str | None
    days_left: int
    source: str = "crm"

    @property
    def is_external(self) -> bool:
        return self.source == "external"

    @property
    def status_label(self) -> str:
        return POLICY_STATUS_LABELS.get(self.status, self.status)

    @property
    def payment_label(self) -> str:
        return PAYMENT_STATUS_LABELS.get(self.payment_status, self.payment_status)

    @property
    def premium_text(self) -> str:
        return money(self.premium_amount)

    @property
    def commission_text(self) -> str:
        return money(self.commission_amount)

    @property
    def is_active_now(self) -> bool:
        return self.status in ACTIVE_POLICY_STATUSES and self.days_left >= 0

    @property
    def is_expiring(self) -> bool:
        return self.status in ACTIVE_POLICY_STATUSES and 0 <= self.days_left <= EXPIRING_DAYS

    @property
    def days_text(self) -> str:
        if self.status == "cancelled":
            return "аннулирован"
        if self.days_left > 0:
            return f"осталось {self.days_left} дн."
        if self.days_left == 0:
            return "истекает сегодня"
        return f"истёк {abs(self.days_left)} дн. назад"

    @property
    def client_url(self) -> str:
        return f"/clients?open={self.client_id}"

    @property
    def request_url(self) -> str | None:
        if self.request_id is None:
            return None
        return f"/requests/{self.request_id}"


@dataclass
class PolicyDirectory:
    rows: list[PolicyRow]
    insurers: list[str]
    filter: PolicyFilter
    total: int = 0
    active_count: int = 0
    expiring_count: int = 0
    premium_text: str = "0,00"
    commission_text: str = "0,00"
    limited: bool = False
    today: date = field(default_factory=date.today)


def _client_name(
    client_type: str | None,
    organization_name: str | None,
    last: str | None,
    first: str | None,
    middle: str | None,
) -> str:
    if client_type == "organization" and organization_name:
        return organization_name
    return " ".join(part for part in (last, first, middle) if part).strip() or "Без имени"


def _vehicle_name(make: str | None, model: str | None, plate: str | None) -> str | None:
    parts = [part for part in (make, model) if part]
    if plate:
        parts.append(plate)
    return " ".join(parts) or None


def _conditions(filters: PolicyFilter, reference: date) -> list[Any]:
    conditions: list[Any] = []
    if filters.q:
        text = filters.q
        compact = "".join(text.split())
        client_name = func.concat_ws(
            " ",
            Client.organization_name,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
        )
        vehicle_text = func.concat_ws(
            " ", Vehicle.make, Vehicle.model, Vehicle.registration_number, Vehicle.vin
        )
        number_match = [IssuedPolicy.policy_number.ilike(f"%{text}%")]
        vehicle_match = [
            vehicle_text.ilike(f"%{text}%"),
            Vehicle.make.ilike(f"%{text}%"),
            Vehicle.model.ilike(f"%{text}%"),
            Vehicle.registration_number.ilike(f"%{text}%"),
            Vehicle.vin.ilike(f"%{text}%"),
        ]
        if compact:
            number_match.append(
                func.replace(IssuedPolicy.policy_number, " ", "").ilike(f"%{compact}%")
            )
            vehicle_match.append(
                func.replace(Vehicle.registration_number, " ", "").ilike(f"%{compact}%")
            )
        conditions.append(
            or_(
                *number_match,
                IssuedPolicy.insurer_name.ilike(f"%{text}%"),
                IssuedPolicy.product_name.ilike(f"%{text}%"),
                client_name.ilike(f"%{text}%"),
                InsuranceRequest.title.ilike(f"%{text}%"),
                *vehicle_match,
            )
        )
    if filters.insurer:
        conditions.append(IssuedPolicy.insurer_name == filters.insurer)
    if filters.status:
        conditions.append(IssuedPolicy.status == filters.status)
    if filters.payment:
        conditions.append(IssuedPolicy.payment_status == filters.payment)
    if filters.expiry == "active":
        conditions.append(IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES))
        conditions.append(IssuedPolicy.end_date >= reference)
    elif filters.expiry == "expiring":
        conditions.append(IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES))
        conditions.append(IssuedPolicy.end_date >= reference)
        conditions.append(IssuedPolicy.end_date <= reference + timedelta(days=EXPIRING_DAYS))
    elif filters.expiry == "expired":
        conditions.append(IssuedPolicy.end_date < reference)
    if filters.end_before is not None:
        conditions.append(IssuedPolicy.end_date <= filters.end_before)
    return conditions


def _select_columns():
    return (
        IssuedPolicy.id,
        IssuedPolicy.client_id,
        IssuedPolicy.request_id,
        Client.last_name,
        Client.first_name,
        Client.middle_name,
        Client.client_type,
        Client.organization_name,
        InsuranceRequest.title.label("request_title"),
        Vehicle.make,
        Vehicle.model,
        Vehicle.registration_number,
        IssuedPolicy.insurer_name,
        IssuedPolicy.product_name,
        IssuedPolicy.policy_number,
        IssuedPolicy.status,
        IssuedPolicy.payment_status,
        IssuedPolicy.source,
        IssuedPolicy.premium_amount,
        IssuedPolicy.commission_amount,
        IssuedPolicy.start_date,
        IssuedPolicy.end_date,
        IssuedPolicy.issued_at,
    )


def list_policies(
    session: Session,
    filters: PolicyFilter | None = None,
    *,
    today: date | None = None,
    limit: int = DEFAULT_LIMIT,
) -> list[PolicyRow]:
    filters = filters or PolicyFilter()
    reference = today or date.today()
    statement = (
        select(*_select_columns())
        .join(Client, Client.id == IssuedPolicy.client_id)
        .outerjoin(InsuranceRequest, InsuranceRequest.id == IssuedPolicy.request_id)
        .outerjoin(Vehicle, Vehicle.id == IssuedPolicy.vehicle_id)
        .where(*_conditions(filters, reference))
        .order_by(IssuedPolicy.end_date.desc(), IssuedPolicy.created_at.desc())
        .limit(limit)
    )
    rows = []
    for row in session.execute(statement).mappings().all():
        rows.append(
            PolicyRow(
                id=row["id"],
                client_id=row["client_id"],
                request_id=row["request_id"],
                client_name=_client_name(
                    row["client_type"],
                    row["organization_name"],
                    row["last_name"],
                    row["first_name"],
                    row["middle_name"],
                ),
                request_title=row["request_title"],
                insurer_name=row["insurer_name"],
                product_name=row["product_name"],
                policy_number=row["policy_number"],
                status=row["status"],
                payment_status=row["payment_status"],
                source=row.get("source", "crm"),
                premium_amount=row["premium_amount"],
                commission_amount=row["commission_amount"],
                start_date=row["start_date"],
                end_date=row["end_date"],
                issued_at=row["issued_at"],
                vehicle_name=_vehicle_name(row["make"], row["model"], row["registration_number"]),
                days_left=(row["end_date"] - reference).days,
            )
        )
    return rows


def list_insurers(session: Session) -> list[str]:
    return list(
        session.scalars(
            select(IssuedPolicy.insurer_name)
            .distinct()
            .order_by(IssuedPolicy.insurer_name)
        ).all()
    )


def policy_directory(
    session: Session,
    filters: PolicyFilter | None = None,
    *,
    today: date | None = None,
    limit: int = DEFAULT_LIMIT,
) -> PolicyDirectory:
    filters = filters or PolicyFilter()
    reference = today or date.today()
    rows = list_policies(session, filters, today=reference, limit=limit)
    return PolicyDirectory(
        rows=rows,
        insurers=list_insurers(session),
        filter=filters,
        total=len(rows),
        active_count=sum(1 for row in rows if row.is_active_now),
        expiring_count=sum(1 for row in rows if row.is_expiring),
        premium_text=money(sum((row.premium_amount for row in rows), Decimal(0))),
        commission_text=money(
            sum((row.commission_amount for row in rows if row.commission_amount is not None), Decimal(0))
        ),
        limited=len(rows) >= limit,
        today=reference,
    )
