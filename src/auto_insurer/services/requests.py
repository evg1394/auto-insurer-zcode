from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    Client,
    InsuranceRequest,
    InsuredObject,
    RequestObject,
    RequestParticipant,
    Vehicle,
)
from ..schemas import (
    InsuranceRequestCreate,
    InsuranceRequestRead,
    InsuranceRequestUpdate,
    RequestObjectCreate,
    RequestObjectRead,
    RequestParticipantCreate,
    RequestParticipantRead,
)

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
TERMINAL_STATUSES = {"issued", "refused", "cancelled"}


def _client_name(client: Client | None) -> str:
    if client is None:
        return "Без имени"
    return " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip() or "Без имени"


def _request_title_client_name(client: Client | None) -> str:
    if client is None:
        return "Без имени"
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
        title=title,
        start_date=data.start_date,
        end_date=data.end_date,
        comment=data.comment,
        product_data_json=data.product_data_json,
    )
    session.add(request)
    session.commit()
    return get_request(session, request.id)


def update_request(
    session: Session,
    request_id: UUID,
    data: InsuranceRequestUpdate,
) -> InsuranceRequestRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None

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
    request.status = data.status
    request.closed_at = datetime.now(UTC) if data.status in TERMINAL_STATUSES else None
    session.commit()
    return get_request(session, request_id)


def delete_request(session: Session, request_id: UUID) -> bool:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return False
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

    participant = RequestParticipant(
        id=uuid4(),
        request_id=request_id,
        client_id=data.client_id,
        role=data.role,
        role_data_json=_prepare_driver_role_data(data, client),
        is_primary=data.is_primary,
    )
    session.add(participant)
    session.flush()
    _sync_driver_application_experience(session, request_id)
    session.commit()
    session.refresh(participant)
    participant.client = client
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
