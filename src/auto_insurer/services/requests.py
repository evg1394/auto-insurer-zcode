from __future__ import annotations

import logging
from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from ..models import (
    Client,
    ClientAddress,
    ClientContact,
    ClientDocument,
    DriverLicense,
    InsuranceQuote,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RefusalReason,
    RequestDataSnapshot,
    RequestDocumentSelection,
    RequestObject,
    RequestParticipant,
    Task,
    Vehicle,
)
from ..schemas import (
    InsuranceRequestCreate,
    InsuranceRequestRead,
    InsuranceRequestUpdate,
    RequestDataSnapshotRead,
    RequestFullSave,
    RequestObjectCreate,
    RequestObjectRead,
    RequestParticipantCreate,
    RequestParticipantRead,
    RequestRefusalUpdate,
)
from .activity import record_event
from .automation import safe_ensure_request_task
from .driver_licenses import save_current_driver_license_from_request
from .request_statuses import ACTIVE_STATUSES
from .status_history import change_request_status

INSURANCE_TYPE_LABELS = {
    "osago": "ОСАГО",
    "kasko": "КАСКО",
    "mortgage": "Ипотечное страхование",
    "accident": "НС",
    "travel": "Путешествия",
    "property": "ИФЛ",
    "dms": "ДМС",
    "ifl": "ИФЛ",
    "vzr": "ВЗР",
    "other": "Страхование",
}

class RequestStatusError(ValueError):
    """A manual request status change violates a business rule."""


def validate_status_change(
    current: str, new: str, *, has_issued_policy: bool, has_sent_quote: bool
) -> None:
    """Reject manual status changes that contradict the request lifecycle rules.

    - `issued` means a policy was actually issued: it is set by recording a policy, never by hand.
    - `awaiting_payment` needs a recorded fact that an offer was handed to the client.
    - An issued request is a closed deal; it can only be cancelled, not silently reopened.
    All other moves stay free so the agent can reopen refused/cancelled requests or reorder stages.
    """
    if new == current:
        return
    if new == "issued" and not has_issued_policy:
        raise RequestStatusError(
            "Статус «Полис оформлен» ставится только после записи оформленного полиса по заявке."
        )
    if new == "quote_sent" and not has_sent_quote:
        raise RequestStatusError(
            "Статус «КП отправлено» ставится после того, как предложение передано клиенту: "
            "отметьте передачу у предложения."
        )
    if new == "awaiting_payment" and not has_sent_quote:
        raise RequestStatusError(
            "Статус «Оформление» ставится после того, как предложение передано клиенту: "
            "отметьте передачу у предложения."
        )
    if current in ("issued", "won") and new != "cancelled":
        raise RequestStatusError(
            "Закрытую заявку нельзя вернуть на другой этап; её можно только отменить."
        )


def _client_name(client: Client | None) -> str:
    if client is None:
        return "Без имени"
    return " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip() or "Без имени"


def _request_title_client_name(client: Client | None) -> str:
    if client is None:
        return "Без имени"
    if getattr(client, "client_type", "person") == "organization":
        return client.organization_name or "Без имени"
    return " ".join(part for part in (client.last_name, client.first_name) if part).strip() or "Без имени"


def _vehicle_name(vehicle: Vehicle) -> str:
    parts = [part for part in (vehicle.make, vehicle.model) if part]
    if vehicle.registration_number:
        parts.append(vehicle.registration_number)
    elif vehicle.vin:
        parts.append(vehicle.vin)
    return " ".join(parts) or "Автомобиль"


def _participant_read(participant: RequestParticipant) -> RequestParticipantRead:
    return RequestParticipantRead(
        id=participant.id,
        client_id=participant.client_id,
        client_name=_client_name(participant.client),
        role=participant.role,
        role_data_json=participant.role_data_json,
        is_primary=participant.is_primary,
        created_at=participant.created_at,
        ended_at=participant.ended_at,
    )


def _request_object_read(link: RequestObject) -> RequestObjectRead:
    insured_object = link.insured_object
    return RequestObjectRead(
        request_id=link.request_id,
        insured_object_id=link.insured_object_id,
        object_type=insured_object.object_type,
        name=insured_object.name,
        vehicle_id=insured_object.vehicle_id,
        role=link.role,
        created_at=link.created_at,
    )


def _request_read(request: InsuranceRequest) -> InsuranceRequestRead:
    return InsuranceRequestRead(
        id=request.id,
        client_id=request.client_id,
        client_name=_client_name(request.client),
        insurance_type=request.insurance_type,
        status=request.status,
        source=request.source,
        title=request.title,
        start_date=request.start_date,
        end_date=request.end_date,
        comment=request.comment,
        product_data_json=request.product_data_json,
        deal_amount=getattr(request, "deal_amount", None),
        refusal_reason_id=request.refusal_reason_id,
        refusal_comment=request.refusal_comment,
        closed_at=request.closed_at,
        created_at=request.created_at,
        updated_at=request.updated_at,
        participants=[
            _participant_read(participant)
            for participant in request.participants
            if participant.ended_at is None
        ],
        objects=[
            _request_object_read(link)
            for link in request.objects
            if link.insured_object.archived_at is None
        ],
    )


def _request_query():
    return (
        select(InsuranceRequest)
        .options(
            selectinload(InsuranceRequest.client),
            selectinload(InsuranceRequest.participants).selectinload(RequestParticipant.client),
            selectinload(InsuranceRequest.objects)
            .selectinload(RequestObject.insured_object)
            .selectinload(InsuredObject.vehicle),
        )
    )


def get_request(session: Session, request_id: UUID) -> InsuranceRequestRead | None:
    request = session.scalar(
        _request_query().where(InsuranceRequest.id == request_id)
    )
    return _request_read(request) if request else None


def list_requests(
    session: Session,
    *,
    client_id: UUID | None = None,
    status: str | None = None,
    insurance_type: str | None = None,
    limit: int = 100,
) -> list[InsuranceRequestRead]:
    query = _request_query().order_by(
        InsuranceRequest.created_at.desc()
    ).limit(limit)
    if client_id is not None:
        query = query.where(InsuranceRequest.client_id == client_id)
    if status is not None:
        query = query.where(InsuranceRequest.status == status)
    if insurance_type is not None:
        query = query.where(InsuranceRequest.insurance_type == insurance_type)
    return [_request_read(request) for request in session.scalars(query).all()]


def board_requests(session: Session) -> dict[str, object]:
    """Requests for the funnel: all active plus a small preview of completed and archived cases."""
    status_rows = session.execute(
        select(InsuranceRequest.status, func.count()).group_by(InsuranceRequest.status)
    ).all()
    counts = {status: count for status, count in status_rows}
    active = list(
        session.scalars(
            _request_query()
            .where(InsuranceRequest.status.in_(ACTIVE_STATUSES))
            .order_by(InsuranceRequest.created_at.desc())
        ).all()
    )
    ordered_by_close = func.coalesce(InsuranceRequest.closed_at, InsuranceRequest.created_at).desc()
    issued = list(
        session.scalars(
            _request_query()
            .where(InsuranceRequest.status == "issued")
            .order_by(ordered_by_close)
            .limit(10)
        ).all()
    )
    archive = list(
        session.scalars(
            _request_query()
            .where(InsuranceRequest.status.in_(("refused", "cancelled")))
            .order_by(ordered_by_close)
            .limit(12)
        ).all()
    )
    return {
        "total": sum(counts.values()),
        "counts": counts,
        "active": [_request_read(request) for request in active],
        "issued": [_request_read(request) for request in issued],
        "archive": [_request_read(request) for request in archive],
    }


def create_request(
    session: Session,
    client_id: UUID,
    data: InsuranceRequestCreate,
) -> InsuranceRequestRead | None:
    client = session.scalar(
        select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
    )
    if client is None:
        return None

    title = data.title.strip() if data.title else ""
    if not title:
        title = f"{INSURANCE_TYPE_LABELS[data.insurance_type]} — {_request_title_client_name(client)}"

    request = InsuranceRequest(
        id=uuid4(),
        client_id=client_id,
        insurance_type=data.insurance_type,
        source=data.source,
        parent_policy_id=data.parent_policy_id,
        title=title,
        start_date=data.start_date,
        end_date=data.end_date,
        comment=data.comment,
        product_data_json=data.product_data_json,
    )
    session.add(request)
    session.flush()
    record_event(
        session, "request.created",
        entity_type="request", entity_id=request.id,
        client_id=client_id, request_id=request.id,
        title=title,
        payload={"insurance_type": data.insurance_type, "status": "draft"},
    )
    session.commit()
    # Every new request gets one «next action» task, chosen by its initial stage.
    safe_ensure_request_task(session, request)
    session.commit()
    return get_request(session, request.id)


def _apply_request_update(
    session: Session, request: InsuranceRequest, data: InsuranceRequestUpdate
) -> None:
    """Apply request fields and status rules without committing (single and full saves)."""
    title = data.title.strip() if data.title else ""
    if not title:
        title = f"{INSURANCE_TYPE_LABELS[data.insurance_type]} — {_request_title_client_name(request.client)}"

    request.insurance_type = data.insurance_type
    request.source = data.source
    request.title = title
    request.start_date = data.start_date
    request.end_date = data.end_date
    request.comment = data.comment
    request.product_data_json = data.product_data_json
    if data.status in {"refused", "cancelled"}:
        request.refusal_reason_id = data.refusal_reason_id
        request.refusal_comment = (data.refusal_comment or "").strip() or None
    else:
        request.refusal_reason_id = None
        request.refusal_comment = None
    if data.status != request.status:
        has_policy = (
            session.scalar(
                select(IssuedPolicy.id)
                .where(
                    IssuedPolicy.request_id == request.id,
                    IssuedPolicy.status.in_(("issued", "active")),
                )
                .limit(1)
            )
            is not None
        )
        has_sent_quote = (
            session.scalar(
                select(InsuranceQuote.id)
                .where(
                    InsuranceQuote.request_id == request.id,
                    InsuranceQuote.sent_to_client_at.is_not(None),
                    InsuranceQuote.status.in_(("offered", "selected")),
                )
                .limit(1)
            )
            is not None
        )
        validate_status_change(
            request.status, data.status, has_issued_policy=has_policy, has_sent_quote=has_sent_quote
        )
    change_request_status(session, request, data.status, "manual")
    if data.status == "cancelled":
        from .issued_policies import cancel_request_policies

        cancel_request_policies(session, request.id)


def update_request(
    session: Session,
    request_id: UUID,
    data: InsuranceRequestUpdate,
) -> InsuranceRequestRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    _apply_request_update(session, request, data)
    session.commit()
    return get_request(session, request_id)


def _sync_participants_full(
    session: Session, request: InsuranceRequest, participants: list
) -> None:
    """Upsert the desired active participants and end the ones no longer listed."""
    desired: dict[tuple[UUID, str], object] = {}
    for item in participants:
        desired[(item.client_id, item.role)] = item
    for (client_id, role), item in desired.items():
        client = session.scalar(
            select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
        )
        if client is None:
            continue
        data = RequestParticipantCreate(
            client_id=client_id, role=role, role_data_json=item.role_data_json,
            is_primary=item.is_primary,
        )
        role_data = _prepare_driver_role_data(data, client)
        if item.is_primary:
            session.query(RequestParticipant).filter(
                RequestParticipant.request_id == request.id,
                RequestParticipant.role == role,
                RequestParticipant.ended_at.is_(None),
            ).update({RequestParticipant.is_primary: False}, synchronize_session=False)
        participant = session.scalar(
            select(RequestParticipant).where(
                RequestParticipant.request_id == request.id,
                RequestParticipant.client_id == client_id,
                RequestParticipant.role == role,
                RequestParticipant.ended_at.is_(None),
            )
        )
        if participant is None:
            participant = RequestParticipant(
                id=uuid4(), request_id=request.id, client_id=client_id, role=role,
                role_data_json=role_data, is_primary=item.is_primary,
            )
            session.add(participant)
        else:
            participant.role_data_json = role_data
            participant.is_primary = item.is_primary
        session.flush()
        if role == "driver":
            save_current_driver_license_from_request(session, client_id, role_data, commit=False)
    active = session.scalars(
        select(RequestParticipant).where(
            RequestParticipant.request_id == request.id,
            RequestParticipant.ended_at.is_(None),
        )
    ).all()
    for participant in active:
        if (participant.client_id, participant.role) not in desired:
            participant.ended_at = datetime.now(UTC)
            participant.is_primary = False


def _sync_objects_full(session: Session, request: InsuranceRequest, objects: list) -> None:
    """Replace the request's vehicle links with the desired set, without internal commits."""
    desired = {item.vehicle_id for item in objects}
    links = session.scalars(
        select(RequestObject).where(RequestObject.request_id == request.id)
    ).all()
    for link in links:
        insured = session.get(InsuredObject, link.insured_object_id)
        if insured is not None and insured.vehicle_id is not None and insured.vehicle_id not in desired:
            session.delete(link)
    session.flush()
    for item in objects:
        vehicle = session.scalar(
            select(Vehicle).where(Vehicle.id == item.vehicle_id, Vehicle.archived_at.is_(None))
        )
        if vehicle is None:
            continue
        if (request.product_data_json or {}).get("trailer") and vehicle.vehicle_category != "C":
            raise ValueError("Прицеп можно указать только для транспортного средства категории C.")
        insured = _get_or_create_vehicle_object(session, item.vehicle_id)
        if insured is None:
            continue
        link = session.scalar(
            select(RequestObject).where(
                RequestObject.request_id == request.id,
                RequestObject.insured_object_id == insured.id,
            )
        )
        if link is None:
            link = RequestObject(
                request_id=request.id, insured_object_id=insured.id, role=item.role
            )
            session.add(link)
        else:
            link.role = item.role
    session.flush()


def save_request_full(
    session: Session,
    *,
    client_id: UUID | None = None,
    request_id: UUID | None = None,
    data: RequestFullSave,
) -> InsuranceRequestRead | None:
    """Save a request together with participants, objects and documents in one transaction."""
    if request_id is not None:
        request = session.get(InsuranceRequest, request_id)
        if request is None:
            return None
        _apply_request_update(session, request, data)
    else:
        if client_id is None:
            raise ValueError("Не указан клиент заявки.")
        client = session.scalar(
            select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
        )
        if client is None:
            return None
        title = data.title.strip() if data.title else ""
        if not title:
            title = f"{INSURANCE_TYPE_LABELS[data.insurance_type]} — {_request_title_client_name(client)}"
        request = InsuranceRequest(
            id=uuid4(),
            client_id=client_id,
            insurance_type=data.insurance_type,
            source=data.source,
            title=title,
            start_date=data.start_date,
            end_date=data.end_date,
            comment=data.comment,
            product_data_json=data.product_data_json,
        )
        session.add(request)
        session.flush()
        record_event(
            session, "request.created",
            entity_type="request", entity_id=request.id,
            client_id=client_id, request_id=request.id,
            title=title,
            payload={"insurance_type": data.insurance_type, "status": "draft"},
        )
    _sync_participants_full(session, request, data.participants)
    _sync_objects_full(session, request, data.objects)
    if data.selected_document_ids:
        from .request_documents import replace_request_document_selections

        replace_request_document_selections(
            session, request.id, data.selected_document_ids, commit=False
        )
    _sync_driver_application_experience(session, request.id)
    safe_ensure_request_task(session, request)
    if data.take_snapshot:
        create_request_snapshot(session, request.id, commit=False)
    session.commit()
    return get_request(session, request.id)


def set_request_refusal(
    session: Session, request_id: UUID, data: RequestRefusalUpdate
) -> InsuranceRequestRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    if request.status not in {"refused", "cancelled"}:
        raise ValueError(
            "Причину можно указать только для отклонённой или отменённой заявки."
        )
    if data.refusal_reason_id is not None and session.get(RefusalReason, data.refusal_reason_id) is None:
        raise ValueError("Причина не найдена.")
    request.refusal_reason_id = data.refusal_reason_id
    request.refusal_comment = (data.refusal_comment or "").strip() or None
    session.commit()
    return get_request(session, request_id)


def delete_request(session: Session, request_id: UUID) -> bool:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return False
    if session.scalar(
        select(IssuedPolicy.id).where(IssuedPolicy.request_id == request_id).limit(1)
    ) is not None:
        raise ValueError(
            "Нельзя удалить заявку: по ней есть оформленный полис. "
            "Сначала удалите полис или отмените заявку."
        )
    from .maintenance import write_safety_copy

    write_safety_copy(session)
    tasks = session.scalars(
        select(Task).where(
            Task.request_id == request_id,
            Task.status.in_(("open", "in_progress")),
        )
    ).all()
    for task in tasks:
        task.status = "cancelled"
        task.completed_at = datetime.now(UTC)
    session.delete(request)
    session.commit()
    return True


def _sync_driver_application_experience(session: Session, request_id: UUID) -> None:
    vehicle_category = session.scalar(
        select(Vehicle.vehicle_category)
        .join(InsuredObject, InsuredObject.vehicle_id == Vehicle.id)
        .join(RequestObject, RequestObject.insured_object_id == InsuredObject.id)
        .where(
            RequestObject.request_id == request_id,
            Vehicle.archived_at.is_(None),
            InsuredObject.archived_at.is_(None),
        )
        .order_by(RequestObject.created_at)
        .limit(1)
    )
    drivers = session.scalars(
        select(RequestParticipant).where(
            RequestParticipant.request_id == request_id,
            RequestParticipant.role == "driver",
            RequestParticipant.ended_at.is_(None),
        )
    ).all()
    for driver in drivers:
        data = dict(driver.role_data_json or {})
        category_dates = data.get("category_experience_start_dates") or {}
        data["application_experience_start_date"] = (
            category_dates.get(vehicle_category) if vehicle_category else None
        )
        driver.role_data_json = data


def _prepare_driver_role_data(data: RequestParticipantCreate, client: Client) -> dict | None:
    if data.role != "driver" or data.role_data_json is None:
        return data.role_data_json
    role_data = dict(data.role_data_json)
    previous = role_data.get("previous_license")
    if isinstance(previous, dict) and previous.get("previous_name_unchanged"):
        previous = dict(previous)
        previous["previous_last_name"] = client.last_name
        previous["previous_first_name"] = client.first_name
        previous["previous_middle_name"] = client.middle_name
        role_data["previous_license"] = previous
    return role_data


def add_request_participant(
    session: Session,
    request_id: UUID,
    data: RequestParticipantCreate,
) -> RequestParticipantRead | None:
    request = session.get(InsuranceRequest, request_id)
    client = session.scalar(
        select(Client).where(Client.id == data.client_id, Client.archived_at.is_(None))
    )
    if request is None or client is None:
        return None

    if data.is_primary:
        session.query(RequestParticipant).filter(
            RequestParticipant.request_id == request_id,
            RequestParticipant.role == data.role,
            RequestParticipant.ended_at.is_(None),
        ).update({RequestParticipant.is_primary: False}, synchronize_session=False)

    role_data = _prepare_driver_role_data(data, client)
    participant = session.scalar(
        select(RequestParticipant).where(
            RequestParticipant.request_id == request_id,
            RequestParticipant.client_id == data.client_id,
            RequestParticipant.role == data.role,
            RequestParticipant.ended_at.is_(None),
        )
    )
    if participant is None:
        participant = RequestParticipant(
            id=uuid4(),
            request_id=request_id,
            client_id=data.client_id,
            role=data.role,
            role_data_json=role_data,
            is_primary=data.is_primary,
        )
        session.add(participant)
    else:
        participant.role_data_json = role_data
        participant.is_primary = data.is_primary
    session.flush()
    _sync_driver_application_experience(session, request_id)
    session.commit()
    session.refresh(participant)
    participant.client = client
    if data.role == "driver":
        # The ВУ typed in the request is the freshest data: keep the client card's current licence in sync.
        try:
            save_current_driver_license_from_request(session, data.client_id, participant.role_data_json)
        except (ValueError, SQLAlchemyError) as error:
            session.rollback()
            logging.getLogger(__name__).warning("Driver licence was not updated: %s", error)
    return _participant_read(participant)


def remove_request_participant(
    session: Session,
    request_id: UUID,
    participant_id: UUID,
) -> bool:
    participant = session.scalar(
        select(RequestParticipant).where(
            RequestParticipant.id == participant_id,
            RequestParticipant.request_id == request_id,
            RequestParticipant.ended_at.is_(None),
        )
    )
    if participant is None:
        return False
    participant.ended_at = datetime.now(UTC)
    participant.is_primary = False
    session.commit()
    return True


def _get_or_create_vehicle_object(
    session: Session,
    vehicle_id: UUID,
) -> InsuredObject | None:
    vehicle = session.scalar(
        select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.archived_at.is_(None))
    )
    if vehicle is None:
        return None

    insured_object = session.scalar(
        select(InsuredObject).where(InsuredObject.vehicle_id == vehicle_id)
    )
    if insured_object is not None:
        if insured_object.archived_at is not None:
            insured_object.archived_at = None
        return insured_object

    insured_object = InsuredObject(
        id=uuid4(),
        object_type="vehicle",
        name=_vehicle_name(vehicle),
        vehicle_id=vehicle.id,
    )
    session.add(insured_object)
    session.flush()
    return insured_object


def add_request_object(
    session: Session,
    request_id: UUID,
    data: RequestObjectCreate,
) -> RequestObjectRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None

    vehicle = session.scalar(
        select(Vehicle).where(Vehicle.id == data.vehicle_id, Vehicle.archived_at.is_(None))
    )
    if vehicle is None:
        return None
    if (request.product_data_json or {}).get("trailer") and vehicle.vehicle_category != "C":
        raise ValueError("Прицеп можно указать только для транспортного средства категории C.")

    insured_object = _get_or_create_vehicle_object(session, data.vehicle_id)
    if insured_object is None:
        return None

    existing = session.scalar(
        select(RequestObject).where(
            RequestObject.request_id == request_id,
            RequestObject.insured_object_id == insured_object.id,
        )
    )
    if existing is not None:
        existing.role = data.role
        session.flush()
        _sync_driver_application_experience(session, request_id)
        session.commit()
        session.refresh(existing)
        return _request_object_read(existing)

    link = RequestObject(
        request_id=request_id,
        insured_object_id=insured_object.id,
        role=data.role,
    )
    session.add(link)
    session.flush()
    _sync_driver_application_experience(session, request_id)
    session.commit()
    session.refresh(link)
    link.insured_object = insured_object
    return _request_object_read(link)


def remove_request_object(
    session: Session,
    request_id: UUID,
    insured_object_id: UUID,
) -> bool:
    link = session.scalar(
        select(RequestObject).where(
            RequestObject.request_id == request_id,
            RequestObject.insured_object_id == insured_object_id,
        )
    )
    if link is None:
        return False
    session.delete(link)
    session.commit()
    return True



def list_request_snapshots(
    session: Session, request_id: UUID
) -> list[RequestDataSnapshotRead] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    rows = session.scalars(
        select(RequestDataSnapshot)
        .where(RequestDataSnapshot.request_id == request_id)
        .order_by(RequestDataSnapshot.version)
    ).all()
    return [RequestDataSnapshotRead.model_validate(row, from_attributes=True) for row in rows]


SNAPSHOT_VERSION_RETRIES = 3


def _next_snapshot_version(session: Session, request_id: UUID) -> int:
    latest = session.scalar(select(RequestDataSnapshot.version)
                            .where(RequestDataSnapshot.request_id == request_id)
                            .order_by(RequestDataSnapshot.version.desc()).limit(1))
    return (latest or 0) + 1


def _insert_request_snapshot(
    session: Session, request_id: UUID, payload: dict, *, commit: bool = True
) -> RequestDataSnapshot:
    """Append a snapshot; a concurrent insert retries with the next free version."""
    version = _next_snapshot_version(session, request_id)
    for attempt in range(SNAPSHOT_VERSION_RETRIES):
        row = RequestDataSnapshot(request_id=request_id, version=version,
                                  snapshot_type="application", data_json=payload)
        session.add(row)
        if commit:
            try:
                session.commit()
            except IntegrityError:
                session.rollback()
                if attempt == SNAPSHOT_VERSION_RETRIES - 1:
                    raise
                version = _next_snapshot_version(session, request_id)
                continue
        else:
            session.flush()
        session.refresh(row)
        return row
    raise AssertionError("snapshot insert must return or raise")


def create_request_snapshot(
    session: Session, request_id: UUID, *, commit: bool = True
) -> RequestDataSnapshotRead | None:
    request = session.scalar(
        _request_query().where(InsuranceRequest.id == request_id)
    )
    if request is None:
        return None

    def iso(value):
        return value.isoformat() if value is not None else None

    selected_documents = session.scalars(
        select(ClientDocument)
        .join(
            RequestDocumentSelection,
            RequestDocumentSelection.client_document_id == ClientDocument.id,
        )
        .where(RequestDocumentSelection.request_id == request_id)
        .order_by(ClientDocument.document_type, ClientDocument.title)
    ).all()
    selected_ids_by_client: dict[UUID, set[UUID]] = {}
    for document in selected_documents:
        selected_ids_by_client.setdefault(document.client_id, set()).add(document.id)

    def client_payload(client: Client) -> dict:
        addresses = session.scalars(
            select(ClientAddress).where(ClientAddress.client_id == client.id)
            .order_by(ClientAddress.is_current.desc(), ClientAddress.created_at.desc())
        ).all()
        licenses = session.scalars(
            select(DriverLicense).where(DriverLicense.client_id == client.id)
            .order_by(DriverLicense.is_current.desc(), DriverLicense.created_at.desc())
        ).all()
        document_ids = selected_ids_by_client.get(client.id, set())
        documents = session.scalars(
            select(ClientDocument).where(
                ClientDocument.client_id == client.id,
                ClientDocument.id.in_(document_ids),
            ).order_by(ClientDocument.is_current.desc(), ClientDocument.created_at.desc())
        ).all()
        contacts = session.scalars(
            select(ClientContact).where(
                ClientContact.client_id == client.id, ClientContact.archived_at.is_(None)
            ).order_by(ClientContact.is_primary.desc(), ClientContact.created_at)
        ).all()
        return {
            "client_id": str(client.id),
            "client_type": client.client_type,
            "name": {"last_name": client.last_name, "first_name": client.first_name,
                     "middle_name": client.middle_name, "birth_date": iso(client.birth_date),
                     "gender": client.gender},
            "identity": {"passport_series": client.passport_series,
                         "passport_number": client.passport_number,
                         "passport_issue_date": iso(client.passport_issue_date),
                         "passport_issued_by": client.passport_issued_by,
                         "passport_department_code": client.passport_department_code,
                         "is_nonresident": client.is_nonresident},
            "organization": {"name": client.organization_name, "tax_id": client.tax_id},
            "contacts": [{"type": contact.contact_type, "value": contact.value,
                          "purpose": contact.purpose, "is_primary": contact.is_primary}
                         for contact in contacts],
            "addresses": [{"id": str(a.id), "full_address": a.full_address,
                           "postal_code": a.postal_code, "region": a.region, "city": a.city,
                           "settlement": a.settlement, "street": a.street, "house": a.house,
                           "flat": a.flat, "is_current": a.is_current,
                           "source": a.source} for a in addresses],
            "driver_licenses": [{"id": str(d.id), "is_current": d.is_current,
                                 "is_foreign": d.is_foreign, "license_country": d.license_country,
                                 "series": d.series, "number": d.number,
                                 "issue_date": iso(d.issue_date), "expiry_date": iso(d.expiry_date),
                                 "issued_by": d.issued_by, "categories": [
                                     {"category": cat.category, "experience_start_date": iso(cat.experience_start_date)}
                                     for cat in d.categories]} for d in licenses],
            "documents": [{"id": str(d.id), "vehicle_id": str(d.vehicle_id) if d.vehicle_id else None,
                           "document_type": d.document_type, "title": d.title, "series": d.series,
                           "number": d.number, "department_code": d.department_code,
                           "issued_by": d.issued_by, "issue_date": iso(d.issue_date),
                           "expiry_date": iso(d.expiry_date), "is_current": d.is_current,
                           "notes": d.notes} for d in documents],
        }

    participants = []
    for participant in request.participants:
        if participant.ended_at is None and participant.client is not None:
            participants.append({"role": participant.role,
                                 "role_data_json": participant.role_data_json,
                                 "client": client_payload(participant.client)})
    objects = []
    for link in request.objects:
        vehicle = link.insured_object.vehicle
        if link.insured_object.archived_at is None and vehicle is not None:
            objects.append({"role": link.role, "vehicle_id": str(vehicle.id),
                            "vehicle": {"make": vehicle.make, "model": vehicle.model,
                                        "year": vehicle.year, "vehicle_category": vehicle.vehicle_category,
                                        "is_foreign_registered": vehicle.is_foreign_registered,
                                        "registration_number": vehicle.registration_number, "vin": vehicle.vin,
                                        "body_number": vehicle.body_number, "chassis_number": vehicle.chassis_number,
                                        "pts_type": vehicle.pts_type, "special_document_mode": vehicle.special_document_mode,
                                        "special_document_type": vehicle.special_document_type,
                                        "pts_series": vehicle.pts_series, "pts_number": vehicle.pts_number,
                                        "pts_issue_date": iso(vehicle.pts_issue_date), "sts_series": vehicle.sts_series,
                                        "sts_number": vehicle.sts_number, "sts_issue_date": iso(vehicle.sts_issue_date)}})

    payload = {
        "request": {"id": str(request.id), "client_id": str(request.client_id),
                    "insurance_type": request.insurance_type, "status": request.status,
                    "source": request.source, "title": request.title,
                    "start_date": iso(request.start_date), "end_date": iso(request.end_date),
                    "product_data_json": request.product_data_json},
        "primary_client": client_payload(request.client),
        "participants": participants,
        "insured_objects": objects,
        "selected_documents": [
            {
                "id": str(document.id),
                "client_id": str(document.client_id),
                "client_name": " ".join(
                    part for part in (
                        document.client.last_name,
                        document.client.first_name,
                        document.client.middle_name,
                    ) if part
                ).strip() or "Без имени",
                "vehicle_id": str(document.vehicle_id) if document.vehicle_id else None,
                "document_type": document.document_type,
                "title": document.title,
                "series": document.series,
                "number": document.number,
                "department_code": document.department_code,
                "issued_by": document.issued_by,
                "issue_date": iso(document.issue_date),
                "expiry_date": iso(document.expiry_date),
                "is_current": document.is_current,
                "notes": document.notes,
            }
            for document in selected_documents
        ],
    }
    row = _insert_request_snapshot(session, request_id, payload, commit=commit)
    return RequestDataSnapshotRead.model_validate(row, from_attributes=True)
