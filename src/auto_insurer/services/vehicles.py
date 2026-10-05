from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, Vehicle
from ..schemas import VehicleCreate, VehicleRead


def _client_name(client: Client | None) -> str | None:
    if client is None:
        return None
    return " ".join(part for part in (client.last_name, client.first_name, client.middle_name) if part) or None


def _vehicle_read(vehicle: Vehicle) -> VehicleRead:
    return VehicleRead(
        id=vehicle.id,
        client_id=vehicle.client_id,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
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
        created_at=vehicle.created_at,
        updated_at=vehicle.updated_at,
    )


def list_client_vehicles(session: Session, client_id: UUID) -> list[VehicleRead]:
    statement = (
        select(Vehicle)
        .where(Vehicle.client_id == client_id, Vehicle.archived_at.is_(None))
        .order_by(Vehicle.make, Vehicle.model, Vehicle.year.desc().nullslast(), Vehicle.created_at.desc())
    )
    return [_vehicle_read(vehicle) for vehicle in session.scalars(statement).all()]


def get_vehicle(session: Session, vehicle_id: UUID) -> Vehicle | None:
    return session.scalar(
        select(Vehicle).where(Vehicle.id == vehicle_id, Vehicle.archived_at.is_(None))
    )


def create_client_vehicle(
    session: Session, client_id: UUID, data: VehicleCreate
) -> VehicleRead | None:
    client = session.get(Client, client_id)
    if client is None or client.archived_at is not None:
        return None
    vehicle = Vehicle(id=uuid4(), client_id=client_id, **data.model_dump())
    session.add(vehicle)
    session.commit()
    session.refresh(vehicle)
    return _vehicle_read(vehicle)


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
    return _vehicle_read(vehicle)


def archive_vehicle(session: Session, vehicle_id: UUID) -> bool:
    vehicle = get_vehicle(session, vehicle_id)
    if vehicle is None:
        return False
    vehicle.archived_at = datetime.now(timezone.utc)
    session.commit()
    return True
