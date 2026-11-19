"""What the client card shows besides the form: the client's policies and request history."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest, IssuedPolicy, RequestStatusHistory, Vehicle
from ..schemas import ClientHistoryEntryRead, ClientPolicyRead


def _vehicle_name(vehicle: Vehicle | None) -> str | None:
    if vehicle is None:
        return None
    parts = [part for part in (vehicle.make, vehicle.model) if part]
    if vehicle.registration_number:
        parts.append(vehicle.registration_number)
    return " ".join(parts) or None


def list_client_policies(
    session: Session, client_id: UUID, *, today: date | None = None
) -> list[ClientPolicyRead] | None:
    if session.get(Client, client_id) is None:
        return None
    policies = session.scalars(
        select(IssuedPolicy)
        .where(IssuedPolicy.client_id == client_id)
        .order_by(IssuedPolicy.end_date.desc(), IssuedPolicy.created_at.desc())
    ).all()
    vehicles = {}
    vehicle_ids = {policy.vehicle_id for policy in policies if policy.vehicle_id}
    if vehicle_ids:
        vehicles = {
            vehicle.id: vehicle
            for vehicle in session.scalars(select(Vehicle).where(Vehicle.id.in_(vehicle_ids))).all()
        }
    reference = today or date.today()
    return [
        ClientPolicyRead(
            id=policy.id,
            request_id=policy.request_id,
            insurer_name=policy.insurer_name,
            product_name=policy.product_name,
            policy_number=policy.policy_number,
            status=policy.status,
            payment_status=policy.payment_status,
            source=getattr(policy, "source", "crm"),
            premium_amount=policy.premium_amount,
            commission_amount=policy.commission_amount,
            currency=policy.currency,
            issued_at=policy.issued_at,
            start_date=policy.start_date,
            end_date=policy.end_date,
            vehicle_name=_vehicle_name(vehicles.get(policy.vehicle_id)),
            days_left=(policy.end_date - reference).days,
        )
        for policy in policies
    ]


def list_client_history(
    session: Session, client_id: UUID, *, limit: int = 10
) -> list[ClientHistoryEntryRead] | None:
    if session.get(Client, client_id) is None:
        return None
    rows = session.execute(
        select(RequestStatusHistory, InsuranceRequest.title)
        .join(InsuranceRequest, RequestStatusHistory.request_id == InsuranceRequest.id)
        .where(InsuranceRequest.client_id == client_id)
        .order_by(RequestStatusHistory.changed_at.desc())
        .limit(limit)
    ).all()
    return [
        ClientHistoryEntryRead(
            id=history.id,
            request_id=history.request_id,
            request_title=title,
            from_status=history.from_status,
            to_status=history.to_status,
            source=history.source,
            changed_at=history.changed_at,
        )
        for history, title in rows
    ]
