from __future__ import annotations

from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ClientVehicleLink, InsuranceQuote, InsuranceRequest, IssuedPolicy
from ..schemas import IssuedPolicyCreate, IssuedPolicyRead
from .automation import safe_ensure_renewal_task
from .status_history import change_request_status


def list_request_policies(session: Session, request_id: UUID) -> list[IssuedPolicyRead] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    policies = session.scalars(
        select(IssuedPolicy)
        .where(IssuedPolicy.request_id == request_id)
        .order_by(IssuedPolicy.start_date.desc(), IssuedPolicy.created_at.desc())
    ).all()
    return [IssuedPolicyRead.model_validate(policy) for policy in policies]


def create_issued_policy(
    session: Session, request_id: UUID, data: IssuedPolicyCreate
) -> IssuedPolicyRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    client_id = data.client_id or request.client_id
    if client_id != request.client_id:
        raise ValueError("Клиент полиса должен совпадать с клиентом заявки.")
    if data.vehicle_id is not None and session.scalar(
        select(ClientVehicleLink.id).where(
            ClientVehicleLink.client_id == client_id,
            ClientVehicleLink.vehicle_id == data.vehicle_id,
        )
    ) is None:
        raise ValueError("Выбранный автомобиль не связан с клиентом заявки.")
    if data.quote_id is not None:
        quote = session.scalar(
            select(InsuranceQuote).where(
                InsuranceQuote.id == data.quote_id, InsuranceQuote.request_id == request_id
            )
        )
        if quote is None:
            raise ValueError("Выбранное предложение не относится к этой заявке.")
    policy = IssuedPolicy(
        id=uuid4(), request_id=request_id, client_id=client_id, vehicle_id=data.vehicle_id,
        quote_id=data.quote_id, insurer_name=data.insurer_name, product_name=data.product_name,
        policy_number=data.policy_number, status=data.status, payment_status=data.payment_status,
        premium_amount=data.premium_amount, currency=data.currency, issued_at=data.issued_at,
        start_date=data.start_date, end_date=data.end_date, notes=data.notes,
    )
    session.add(policy)
    # Creating a policy is the explicit issuance event. Quote selection alone never does this.
    if data.status in {"issued", "active"}:
        change_request_status(session, request, "issued", "policy")
        request.needs_fresh_calculation = False
    safe_ensure_renewal_task(session, request, policy)
    session.commit()
    session.refresh(policy)
    return IssuedPolicyRead.model_validate(policy)
