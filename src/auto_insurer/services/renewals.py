"""Policy drawer and the 60/30/14 renewal tracker."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    Client,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RequestObject,
    RequestParticipant,
    Vehicle,
)
from ..schemas import InsuranceRequestCreate, RequestObjectCreate, RequestParticipantCreate
from .analytics import money
from .client_card import _vehicle_name
from .dashboard import is_renewed
from .request_statuses import TERMINAL_STATUSES
from .requests import add_request_object, add_request_participant, create_request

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
RENEWAL_BUCKETS = (14, 30, 60)
RENEWAL_WINDOW_DAYS = 60


@dataclass(frozen=True)
class RenewalRow:
    policy_id: Any
    client_id: Any
    client_name: str
    insurer_name: str
    product_name: str | None
    policy_number: str | None
    vehicle_name: str | None
    end_date: date
    days_left: int
    premium_text: str
    commission_text: str
    premium_amount: Decimal
    commission_amount: Decimal
    request_id: Any
    bucket: int
    source: str = "crm"

    @property
    def is_external(self) -> bool:
        return self.source == "external"

    @property
    def client_url(self) -> str:
        return f"/clients/{self.client_id}"

    @property
    def request_url(self) -> str | None:
        return f"/requests/{self.request_id}" if self.request_id else None


@dataclass
class RenewalsOverview:
    rows: list[RenewalRow]
    counts: dict[int, int]
    total_premium_text: str
    today: date


def _client_name(client: Client | None) -> str:
    if client is None:
        return "Без имени"
    if getattr(client, "client_type", "person") == "organization":
        return client.organization_name or "Без имени"
    return " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip() or "Без имени"


def list_renewal_candidates(
    session: Session, *, today: date | None = None, window_days: int = RENEWAL_WINDOW_DAYS
) -> list[RenewalRow]:
    reference = today or date.today()
    horizon = reference + timedelta(days=window_days)
    policies = session.scalars(
        select(IssuedPolicy)
        .where(
            IssuedPolicy.status.in_(("issued", "active")),
            IssuedPolicy.end_date >= reference,
            IssuedPolicy.end_date <= horizon,
        )
        .order_by(IssuedPolicy.end_date.asc())
    ).all()
    if not policies:
        return []
    client_ids = {policy.client_id for policy in policies}
    clients = {
        client.id: client
        for client in session.scalars(select(Client).where(Client.id.in_(client_ids))).all()
    }
    vehicles = {
        vehicle.id: vehicle
        for vehicle in session.scalars(
            select(Vehicle).where(Vehicle.id.in_({p.vehicle_id for p in policies if p.vehicle_id}))
        ).all()
    }
    # Same renewal logic as the dashboard: a later policy for the same car/product hides the old one.
    all_policies = session.scalars(
        select(IssuedPolicy).where(
            IssuedPolicy.client_id.in_(client_ids),
            IssuedPolicy.status.in_(("issued", "active")),
        )
    ).all()
    dicts = [
        {
            "id": policy.id,
            "client_id": policy.client_id,
            "vehicle_id": policy.vehicle_id,
            "product_name": policy.product_name,
            "end_date": policy.end_date,
        }
        for policy in all_policies
    ]
    rows: list[RenewalRow] = []
    for policy in policies:
        item = {
            "id": policy.id,
            "client_id": policy.client_id,
            "vehicle_id": policy.vehicle_id,
            "product_name": policy.product_name,
            "end_date": policy.end_date,
        }
        if is_renewed(item, [other for other in dicts if other["id"] != policy.id]):
            continue
        days_left = (policy.end_date - reference).days
        bucket = next((value for value in RENEWAL_BUCKETS if days_left <= value), RENEWAL_BUCKETS[-1])
        vehicle = vehicles.get(policy.vehicle_id)
        rows.append(
            RenewalRow(
                policy_id=policy.id,
                client_id=policy.client_id,
                client_name=_client_name(clients.get(policy.client_id)),
                insurer_name=policy.insurer_name,
                product_name=policy.product_name,
                policy_number=policy.policy_number,
                vehicle_name=_vehicle_name(vehicle),
                end_date=policy.end_date,
                days_left=days_left,
                premium_text=money(policy.premium_amount),
                commission_text=money(policy.commission_amount),
                premium_amount=policy.premium_amount,
                commission_amount=policy.commission_amount or Decimal(0),
                request_id=policy.request_id,
                bucket=bucket,
                source=policy.source,
            )
        )
    rows.sort(key=lambda row: (row.end_date, row.client_name))
    return rows


def renewals_overview(session: Session, *, today: date | None = None) -> RenewalsOverview:
    reference = today or date.today()
    rows = list_renewal_candidates(session, today=reference)
    counts = {value: sum(1 for row in rows if row.bucket == value) for value in RENEWAL_BUCKETS}
    premium = sum((item.premium_amount for item in rows), Decimal(0))
    return RenewalsOverview(
        rows=rows, counts=counts, total_premium_text=money(premium), today=reference
    )


def get_policy_detail(session: Session, policy_id: UUID, *, today: date | None = None) -> dict[str, Any] | None:
    policy = session.get(IssuedPolicy, policy_id)
    if policy is None:
        return None
    client = session.get(Client, policy.client_id)
    request = session.get(InsuranceRequest, policy.request_id) if policy.request_id else None
    vehicle = session.get(Vehicle, policy.vehicle_id) if policy.vehicle_id else None
    reference = today or date.today()
    return {
        "id": policy.id,
        "client_id": policy.client_id,
        "client_name": _client_name(client),
        "request_id": policy.request_id,
        "request_title": request.title if request else None,
        "insurer_name": policy.insurer_name,
        "product_name": policy.product_name,
        "policy_number": policy.policy_number,
        "status": policy.status,
        "status_label": POLICY_STATUS_LABELS.get(policy.status, policy.status),
        "source": policy.source,
        "source_label": "Внешний полис" if policy.source == "external" else "Полис CRM",
        "is_external": policy.source == "external",
        "payment_status": policy.payment_status,
        "payment_label": PAYMENT_STATUS_LABELS.get(policy.payment_status, policy.payment_status),
        "premium_text": money(policy.premium_amount),
        "premium_amount": policy.premium_amount,
        "commission_text": money(policy.commission_amount),
        "commission_amount": policy.commission_amount,
        "currency": policy.currency,
        "issued_at": policy.issued_at,
        "start_date": policy.start_date,
        "end_date": policy.end_date,
        "days_left": (policy.end_date - reference).days,
        "vehicle_id": policy.vehicle_id,
        "vehicle_name": _vehicle_name(vehicle),
        "notes": policy.notes,
        "request_url": f"/requests/{policy.request_id}" if policy.request_id else None,
        "client_url": f"/clients/{policy.client_id}",
    }


def _renewal_dates(policy: IssuedPolicy) -> tuple[date, date]:
    """Renewal covers the same length as the original policy, starting the day after it ends."""
    start = policy.end_date + timedelta(days=1)
    duration_days = (policy.end_date - policy.start_date).days + 1
    end = start + timedelta(days=duration_days - 1)
    return start, end


def renew_policy(session: Session, policy_id: UUID, *, today: date | None = None) -> UUID | None:
    """Create one renewal request with the same client, objects, participants and product data."""
    policy = session.get(IssuedPolicy, policy_id)
    if policy is None:
        return None
    client = session.get(Client, policy.client_id)
    if client is None:
        return None
    old_request = session.get(InsuranceRequest, policy.request_id) if policy.request_id else None
    start, end = _renewal_dates(policy)
    title = f"Продление: {policy.insurer_name} — {_client_name(client)}"[:255]
    existing = session.scalar(
        select(InsuranceRequest).where(
            InsuranceRequest.client_id == policy.client_id,
            InsuranceRequest.title == title,
            InsuranceRequest.status.not_in(TERMINAL_STATUSES),
        ).limit(1)
    )
    if existing is not None:
        return existing.id
    insurance_type = old_request.insurance_type if old_request else "other"
    product_data = old_request.product_data_json if old_request else None
    try:
        new_request = create_request(
            session,
            policy.client_id,
            InsuranceRequestCreate(
                insurance_type=insurance_type,
                source="renewal",
                title=title,
                start_date=start,
                end_date=end,
                product_data_json=product_data,
            ),
        )
    except ValueError:
        return None
    if new_request is None:
        return None
    if old_request is not None:
        copied_participants = False
        participants = session.scalars(
            select(RequestParticipant).where(
                RequestParticipant.request_id == old_request.id,
                RequestParticipant.ended_at.is_(None),
            )
        ).all()
        for participant in participants:
            try:
                add_request_participant(
                    session,
                    new_request.id,
                    RequestParticipantCreate(
                        client_id=participant.client_id,
                        role=participant.role,
                        role_data_json=participant.role_data_json,
                        is_primary=participant.is_primary,
                    ),
                )
                copied_participants = True
            except ValueError:
                continue
        if not copied_participants:
            for role in ("policyholder", "owner"):
                add_request_participant(
                    session,
                    new_request.id,
                    RequestParticipantCreate(client_id=policy.client_id, role=role, is_primary=True),
                )
        objects = session.scalars(
            select(RequestObject).where(RequestObject.request_id == old_request.id)
        ).all()
        copied_vehicle = False
        for link in objects:
            insured = session.get(InsuredObject, link.insured_object_id)
            vehicle_id = insured.vehicle_id if insured else None
            if vehicle_id:
                try:
                    add_request_object(
                        session, new_request.id, RequestObjectCreate(vehicle_id=vehicle_id)
                    )
                    copied_vehicle = True
                except ValueError:
                    continue
        if not copied_vehicle and policy.vehicle_id:
            try:
                add_request_object(
                    session, new_request.id, RequestObjectCreate(vehicle_id=policy.vehicle_id)
                )
            except ValueError:
                pass
    else:
        # A policy brought from another agent has no request to copy from: fill in the client and the car.
        for role in ("policyholder", "owner"):
            add_request_participant(
                session,
                new_request.id,
                RequestParticipantCreate(client_id=policy.client_id, role=role, is_primary=True),
            )
        if policy.vehicle_id:
            try:
                add_request_object(
                    session, new_request.id, RequestObjectCreate(vehicle_id=policy.vehicle_id)
                )
            except ValueError:
                pass
    return new_request.id
