from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientRelationship, ClientVehicleLink, Vehicle
from ..schemas import VehicleCreate, VehicleRead, VehicleSearchResult


def _client_name(client: Client | None) -> str | None:
    if client is None:
        return None
    return " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip() or "Без имени"


def _vehicle_title(vehicle: Vehicle) -> str:
    parts = [part for part in (vehicle.make, vehicle.model) if part]
    if vehicle.year:
        parts.append(str(vehicle.year))
    return ", ".join(parts) if parts else "Автомобиль"


def _vehicle_read(
    vehicle: Vehicle,
    *,
    association_type: str = "direct",
    association_client_id: UUID | None = None,
    association_client_name: str | None = None,
) -> VehicleRead:
    return VehicleRead(
        id=vehicle.id,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        vehicle_category=vehicle.vehicle_category,
        is_foreign_registered=vehicle.is_foreign_registered,
        registration_number=vehicle.registration_number,
        vin=vehicle.vin,
        body_number=vehicle.body_number,
        chassis_number=vehicle.chassis_number,
        pts_type=vehicle.pts_type,
        special_document_mode=vehicle.special_document_mode,
        special_document_type=vehicle.special_document_type,
        pts_series=vehicle.pts_series,
        pts_number=vehicle.pts_number,
        pts_issue_date=vehicle.pts_issue_date,
        sts_series=vehicle.sts_series,
        sts_number=vehicle.sts_number,
        sts_issue_date=vehicle.sts_issue_date,
        comment=vehicle.comment,
        association_type=association_type,
        association_client_id=association_client_id,
        association_client_name=association_client_name,
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
    )


def _related_client_ids(session: Session, client_id: UUID) -> list[UUID]:
    rows = session.scalars(
        select(ClientRelationship).where(
            or_(
                ClientRelationship.client_id == client_id,
                ClientRelationship.related_client_id == client_id,
            )
        )
    ).all()
    result: set[UUID] = set()
    for relationship in rows:
        result.add(
            relationship.related_client_id
            if relationship.client_id == client_id
            else relationship.client_id
        )
    return sorted(result, key=str)


def list_client_vehicles(
    session: Session, client_id: UUID, *, include_related: bool = True
) -> list[VehicleRead]:
    direct_links = session.scalars(
        select(ClientVehicleLink)
        .where(ClientVehicleLink.client_id == client_id)
        .options(selectinload(ClientVehicleLink.vehicle))
    ).all()

    result: list[VehicleRead] = []
    seen_vehicle_ids: set[UUID] = set()
    for link in direct_links:
        vehicle = link.vehicle
        if vehicle.archived_at is not None:
            continue
        seen_vehicle_ids.add(vehicle.id)
        result.append(
            _vehicle_read(
                vehicle,
                association_type="direct",
                association_client_id=client_id,
                association_client_name="Этот клиент",
            )
        )

    if not include_related:
        return result

    related_ids = _related_client_ids(session, client_id)
    if not related_ids:
        return result

    related_links = session.scalars(
        select(ClientVehicleLink)
        .where(ClientVehicleLink.client_id.in_(related_ids))
        .options(
            selectinload(ClientVehicleLink.vehicle),
            selectinload(ClientVehicleLink.client),
        )
        .order_by(ClientVehicleLink.created_at)
    ).all()

    related_sources: dict[UUID, list[str]] = {}
    related_vehicles: dict[UUID, Vehicle] = {}
    for link in related_links:
        vehicle = link.vehicle
        if vehicle.archived_at is not None or vehicle.id in seen_vehicle_ids:
            continue
        related_vehicles[vehicle.id] = vehicle
        source_name = _client_name(link.client)
        if source_name:
            related_sources.setdefault(vehicle.id, []).append(source_name)

    for vehicle in sorted(
        related_vehicles.values(),
        key=lambda item: (item.make or "", item.model or "", item.year or 0, str(item.id)),
    ):
        names = list(dict.fromkeys(related_sources.get(vehicle.id, [])))
        result.append(
            _vehicle_read(
                vehicle,
                association_type="related",
                association_client_name=", ".join(names) or "связанного клиента",
            )
        )
    return result


def get_vehicle(session: Session, vehicle_id: UUID) -> Vehicle | None:
    return session.scalar(
        select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.archived_at.is_(None))
    )


def create_client_vehicle(
    session: Session, client_id: UUID, data: VehicleCreate
) -> VehicleRead | None:
    client = session.scalar(
        select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
    )
    if client is None:
        return None

    vehicle = Vehicle(id=uuid4(), **data.model_dump())
    session.add(vehicle)
    session.flush()
    link = ClientVehicleLink(id=uuid4(), client_id=client_id, vehicle_id=vehicle.id)
    session.add(link)
    session.commit()
    session.refresh(vehicle)
    return _vehicle_read(
        vehicle,
        association_type="direct",
        association_client_id=client_id,
        association_client_name="Этот клиент",
    )


def link_existing_vehicle(
    session: Session, client_id: UUID, vehicle_id: UUID
) -> VehicleRead | None:
    client = session.scalar(
        select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
    )
    vehicle = get_vehicle(session, vehicle_id)
    if client is None or vehicle is None:
        return None

    existing = session.scalar(
        select(ClientVehicleLink).where(
            ClientVehicleLink.client_id == client_id,
            ClientVehicleLink.vehicle_id == vehicle_id,
        )
    )
    if existing is None:
        session.add(
            ClientVehicleLink(id=uuid4(), client_id=client_id, vehicle_id=vehicle_id)
        )
        session.commit()

    return _vehicle_read(
        vehicle,
        association_type="direct",
        association_client_id=client_id,
        association_client_name="Этот клиент",
    )


def unlink_client_vehicle(session: Session, client_id: UUID, vehicle_id: UUID) -> bool:
    link = session.scalar(
        select(ClientVehicleLink).where(
            ClientVehicleLink.client_id == client_id,
            ClientVehicleLink.vehicle_id == vehicle_id,
        )
    )
    if link is None:
        return False
    session.delete(link)
    session.commit()
    return True


def search_vehicles(
    session: Session,
    query: str,
    limit: int = 20,
) -> list[VehicleSearchResult]:
    raw_query = query.strip()
    if not raw_query:
        return []

    normalized = raw_query.upper()
    plate_query = normalized.translate(str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ"))
    folded = raw_query.casefold()
    statement = (
        select(Vehicle)
        .where(Vehicle.archived_at.is_(None))
        .options(selectinload(Vehicle.client_links).selectinload(ClientVehicleLink.client))
        .order_by(Vehicle.make, Vehicle.model, Vehicle.year.desc().nullslast())
    )

    results = []
    for vehicle in session.scalars(statement).unique().all():
        stored_plate = "".join((vehicle.registration_number or "").upper().split()).translate(
            str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ")
        )
        matched = (
            folded in (vehicle.make or "").casefold()
            or folded in (vehicle.model or "").casefold()
            or (vehicle.registration_number and normalized in vehicle.registration_number.upper())
            or (stored_plate and plate_query in stored_plate)
            or (vehicle.vin and normalized in vehicle.vin.upper())
            or (vehicle.body_number and normalized in vehicle.body_number.upper())
            or (vehicle.chassis_number and normalized in vehicle.chassis_number.upper())
        )
        if not matched:
            continue
        names = [
            name
            for name in (_client_name(link.client) for link in vehicle.client_links)
            if name
        ]
        results.append(
            VehicleSearchResult(
                id=vehicle.id,
                title=_vehicle_title(vehicle),
                details=" · ".join(
                    value
                    for value in (
                        f"госномер {vehicle.registration_number}"
                        if vehicle.registration_number
                        else "",
                        f"VIN {vehicle.vin}" if vehicle.vin else "",
                    )
                    if value
                )
                or "Идентификаторы не заполнены",
                associated_client_names=list(dict.fromkeys(names)),
            )
        )
        if len(results) >= limit:
            break
    return results


def update_vehicle(
    session: Session, vehicle_id: UUID, data: VehicleCreate
) -> VehicleRead | None:
    vehicle = get_vehicle(session, vehicle_id)
    if vehicle is None:
        return None
    for field, value in data.model_dump().items():
        setattr(vehicle, field, value)
    session.commit()
    session.refresh(vehicle)

    link = session.scalar(
        select(ClientVehicleLink)
        .where(ClientVehicleLink.vehicle_id == vehicle_id)
        .order_by(ClientVehicleLink.created_at)
    )
    return _vehicle_read(
        vehicle,
        association_type="direct",
        association_client_id=link.client_id if link else None,
        association_client_name="Этот клиент" if link else None,
    )


def archive_vehicle(session: Session, vehicle_id: UUID) -> bool:
    vehicle = get_vehicle(session, vehicle_id)
    if vehicle is None:
        return False
    vehicle.archived_at = datetime.now(UTC)
    session.commit()
    return True
