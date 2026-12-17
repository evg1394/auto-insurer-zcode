from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import (
    Client,
    ClientVehicleLink,
    InsuranceQuote,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RequestObject,
    Task,
)
from ..schemas import (
    ExternalPolicyCreate,
    IssuedPolicyCreate,
    IssuedPolicyRead,
    IssuedPolicyUpdate,
    PolicyEdit,
)
from .activity import record_event
from .automation import (
    _renewal_title,
    ensure_client_renewal_task,
    ensure_renewal_task,
    renewal_task_dates,
    safe_ensure_client_renewal_task,
    safe_ensure_renewal_task,
)
from .maintenance import write_safety_copy
from .status_history import change_request_status
from .trash import policy_payload, store_deleted


def list_request_policies(session: Session, request_id: UUID) -> list[IssuedPolicyRead] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    policies = session.scalars(
        select(IssuedPolicy)
        .where(IssuedPolicy.request_id == request_id)
        .order_by(IssuedPolicy.start_date.desc(), IssuedPolicy.created_at.desc())
    ).all()
    return [IssuedPolicyRead.model_validate(policy) for policy in policies]


def _request_vehicle_id(session: Session, request_id: UUID) -> UUID | None:
    return session.scalar(
        select(InsuredObject.vehicle_id)
        .join(RequestObject, RequestObject.insured_object_id == InsuredObject.id)
        .where(RequestObject.request_id == request_id, InsuredObject.vehicle_id.is_not(None))
        .order_by(RequestObject.created_at)
        .limit(1)
    )


def create_issued_policy(
    session: Session, request_id: UUID, data: IssuedPolicyCreate
) -> IssuedPolicyRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    client_id = data.client_id or request.client_id
    if client_id != request.client_id:
        raise ValueError("Клиент полиса должен совпадать с клиентом задачи.")
    vehicle_id = data.vehicle_id
    if vehicle_id is None:
        vehicle_id = _request_vehicle_id(session, request_id)
    if data.vehicle_id is not None and session.scalar(
        select(ClientVehicleLink.id).where(
            ClientVehicleLink.client_id == client_id,
            ClientVehicleLink.vehicle_id == data.vehicle_id,
        )
    ) is None:
        raise ValueError("Выбранный автомобиль не связан с клиентом задачи.")
    if data.quote_id is not None:
        quote = session.scalar(
            select(InsuranceQuote).where(
                InsuranceQuote.id == data.quote_id, InsuranceQuote.request_id == request_id
            )
        )
        if quote is None:
            raise ValueError("Выбранное предложение не относится к этой задаче.")
    policy = IssuedPolicy(
        id=uuid4(), request_id=request_id, client_id=client_id, vehicle_id=vehicle_id,
        quote_id=data.quote_id, insurer_name=data.insurer_name, product_name=data.product_name,
        policy_number=data.policy_number, status=data.status, payment_status=data.payment_status,
        premium_amount=data.premium_amount, commission_amount=data.commission_amount,
        currency=data.currency, issued_at=data.issued_at,
        start_date=data.start_date, end_date=data.end_date, notes=data.notes,
    )
    session.add(policy)
    # Creating a policy is the explicit issuance event. Quote selection alone never does this.
    if data.status in {"issued", "active"}:
        change_request_status(session, request, "issued", "policy")
        request.needs_fresh_calculation = False
    try:
        # Surface a duplicate insurer+number here, before the optional renewal task touches the session.
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Полис этой страховой компании с таким номером уже записан.") from error
    safe_ensure_renewal_task(session, request, policy)
    record_event(
        session, "policy.issued",
        entity_type="policy", entity_id=policy.id, client_id=client_id, request_id=request_id,
        title=f"{data.insurer_name} · {data.product_name or 'полис'}",
        payload={
            "policy_number": data.policy_number,
            "premium": str(data.premium_amount),
            "status": data.status,
        },
    )
    _commit_policy(session)
    session.refresh(policy)
    return IssuedPolicyRead.model_validate(policy)


def _commit_policy(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Полис этой страховой компании с таким номером уже записан.") from error


def create_client_policy(
    session: Session, client_id: UUID, data: ExternalPolicyCreate
) -> IssuedPolicyRead | None:
    """Add a policy the client already has from another agent: no request, only the client's data."""
    client = session.scalar(
        select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
    )
    if client is None:
        return None
    if data.vehicle_id is not None and session.scalar(
        select(ClientVehicleLink.id).where(
            ClientVehicleLink.client_id == client_id,
            ClientVehicleLink.vehicle_id == data.vehicle_id,
        )
    ) is None:
        raise ValueError("Выбранный автомобиль не связан с клиентом.")
    policy = IssuedPolicy(
        id=uuid4(), request_id=None, client_id=client_id, vehicle_id=data.vehicle_id,
        quote_id=None, insurer_name=data.insurer_name, product_name=data.product_name,
        policy_number=data.policy_number, status="active", payment_status=data.payment_status,
        source="external", premium_amount=data.premium_amount,
        commission_amount=data.commission_amount, currency="RUB",
        issued_at=data.issued_at, start_date=data.start_date, end_date=data.end_date,
        notes=data.notes,
    )
    session.add(policy)
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Полис этой страховой компании с таким номером уже записан.") from error
    safe_ensure_client_renewal_task(session, policy)
    record_event(
        session, "policy.added",
        entity_type="policy", entity_id=policy.id, client_id=client_id,
        title=f"{data.insurer_name} · {data.product_name or 'полис'}",
        payload={
            "policy_number": data.policy_number,
            "premium": str(data.premium_amount),
            "end_date": data.end_date.isoformat(),
            "source": "external",
        },
    )
    _commit_policy(session)
    session.refresh(policy)
    return IssuedPolicyRead.model_validate(policy)


def _sync_renewal_task(session: Session, policy: IssuedPolicy) -> None:
    """Keep the open renewal task of the policy in line with its dates and status."""
    task = session.scalar(
        select(Task).where(
            Task.policy_id == policy.id,
            Task.task_type == "renewal",
            Task.status.in_(("open", "in_progress")),
        )
    )
    if policy.status not in {"issued", "active"}:
        if task is not None:
            task.status = "cancelled"
            task.completed_at = datetime.now(UTC)
        return
    dates = renewal_task_dates(policy.end_date, date.today())
    if dates is None:
        if task is not None:
            task.status = "cancelled"
            task.completed_at = datetime.now(UTC)
        return
    start, due = dates
    if task is not None:
        task.client_id = policy.client_id
        task.title = _renewal_title(policy)
        task.start_date = start
        task.due_date = due
        task.base_start_date = start
        task.base_due_date = due
        return
    if policy.request_id:
        request = session.get(InsuranceRequest, policy.request_id)
        if request is not None:
            ensure_renewal_task(session, request, policy)
    else:
        ensure_client_renewal_task(session, policy)


def update_policy(session: Session, policy_id: UUID, data: PolicyEdit) -> IssuedPolicyRead | None:
    """Correct the data of any recorded policy; no request status changes."""
    policy = session.get(IssuedPolicy, policy_id)
    if policy is None:
        return None
    vehicle_id = data.vehicle_id
    if vehicle_id is None and policy.request_id is not None:
        vehicle_id = policy.vehicle_id or _request_vehicle_id(session, policy.request_id)
    if vehicle_id is not None and session.scalar(
        select(ClientVehicleLink.id).where(
            ClientVehicleLink.client_id == policy.client_id,
            ClientVehicleLink.vehicle_id == vehicle_id,
        )
    ) is None:
        raise ValueError("Выбранный автомобиль не связан с клиентом.")
    policy.insurer_name = data.insurer_name
    policy.product_name = data.product_name
    policy.policy_number = data.policy_number
    policy.status = data.status
    policy.payment_status = data.payment_status
    policy.premium_amount = data.premium_amount
    policy.commission_amount = data.commission_amount
    policy.issued_at = data.issued_at
    policy.start_date = data.start_date
    policy.end_date = data.end_date
    policy.vehicle_id = vehicle_id
    policy.notes = data.notes
    try:
        session.flush()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Полис этой страховой компании с таким номером уже записан.") from error
    _sync_renewal_task(session, policy)
    record_event(
        session, "policy.updated",
        entity_type="policy", entity_id=policy.id,
        client_id=policy.client_id, request_id=policy.request_id,
        title=f"{policy.insurer_name} · {policy.product_name or 'полис'}",
        payload={"policy_number": policy.policy_number, "end_date": policy.end_date.isoformat()},
    )
    _commit_policy(session)
    session.refresh(policy)
    return IssuedPolicyRead.model_validate(policy)


def delete_policy(session: Session, policy_id: UUID) -> dict[str, object] | None:
    """Remove a policy after a safety copy; its open reminders are cancelled, the request stays."""
    policy = session.get(IssuedPolicy, policy_id)
    if policy is None:
        return None
    safety = write_safety_copy(session)
    title = f"{policy.insurer_name} · {policy.product_name or 'полис'}"
    payload = {"policy_number": policy.policy_number, "source": policy.source}
    tasks = session.scalars(
        select(Task).where(Task.policy_id == policy.id, Task.status.in_(("open", "in_progress")))
    ).all()
    for task in tasks:
        task.status = "cancelled"
        task.completed_at = datetime.now(UTC)
    request = session.get(InsuranceRequest, policy.request_id) if policy.request_id else None
    other_active = None
    if request is not None:
        other_active = session.scalar(
            select(IssuedPolicy.id).where(
                IssuedPolicy.request_id == request.id,
                IssuedPolicy.id != policy.id,
                IssuedPolicy.status.in_(("issued", "active")),
            ).limit(1)
        )
    record_event(
        session, "policy.deleted",
        entity_type="policy", entity_id=policy.id,
        client_id=policy.client_id, request_id=policy.request_id,
        title=title, payload=payload,
    )
    store_deleted(session, "policy", policy.id, title, policy_payload(policy))
    session.delete(policy)
    if request is not None and request.status == "issued" and other_active is None:
        change_request_status(session, request, "awaiting_payment", "policy_deleted")
    session.commit()
    return {
        "deleted": True,
        "tasks_cancelled": len(tasks),
        "safety_copy": str(safety),
    }


def update_issued_policy(
    session: Session, request_id: UUID, policy_id: UUID, data: IssuedPolicyUpdate
) -> IssuedPolicyRead | None:
    """Fill in what becomes known later (number after payment, payment status, notes)."""
    policy = session.scalar(
        select(IssuedPolicy).where(IssuedPolicy.id == policy_id, IssuedPolicy.request_id == request_id)
    )
    if policy is None:
        return None
    fields = data.model_fields_set
    if "policy_number" in fields:
        policy.policy_number = (data.policy_number or "").strip() or None
    if data.payment_status is not None:
        policy.payment_status = data.payment_status
    if data.status is not None:
        policy.status = data.status
    if "notes" in fields:
        policy.notes = (data.notes or "").strip() or None
    if "commission_amount" in fields:
        policy.commission_amount = data.commission_amount
    if policy.policy_number is None and policy.payment_status != "unpaid":
        session.rollback()
        raise ValueError("Укажите номер полиса: без номера можно сохранить только неоплаченный полис.")
    request = session.get(InsuranceRequest, request_id)
    if (
        request is not None
        and policy.status in {"issued", "active"}
        and request.status not in ("refused", "cancelled")
    ):
        change_request_status(session, request, "issued", "policy")
        request.needs_fresh_calculation = False
    _sync_renewal_task(session, policy)
    _commit_policy(session)
    session.refresh(policy)
    return IssuedPolicyRead.model_validate(policy)


def cancel_request_policies(session: Session, request_id: UUID) -> int:
    """Cancel the active policies of a cancelled request and stop their renewal reminders."""
    policies = session.scalars(
        select(IssuedPolicy).where(
            IssuedPolicy.request_id == request_id,
            IssuedPolicy.status.in_(("issued", "active")),
        )
    ).all()
    for policy in policies:
        policy.status = "cancelled"
        _sync_renewal_task(session, policy)
    return len(policies)
