"""Non-vehicle insured objects: CRUD for a client card."""
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, ClientObject
from ..schemas import ClientObjectCreate


def list_client_objects(session: Session, client_id: UUID) -> list[ClientObject]:
    return list(
        session.scalars(
            select(ClientObject)
            .where(ClientObject.client_id == client_id)
            .order_by(ClientObject.created_at.desc())
        ).all()
    )


def create_client_object(
    session: Session, client_id: UUID, data: ClientObjectCreate
) -> ClientObject | None:
    if session.get(Client, client_id) is None:
        return None
    obj = ClientObject(client_id=client_id, **data.model_dump())
    session.add(obj)
    session.commit()
    session.refresh(obj)
    return obj


def update_client_object(
    session: Session, client_id: UUID, object_id: UUID, data: ClientObjectCreate
) -> ClientObject | None:
    obj = session.scalar(
        select(ClientObject).where(
            ClientObject.id == object_id, ClientObject.client_id == client_id
        )
    )
    if obj is None:
        return None
    for key, value in data.model_dump().items():
        setattr(obj, key, value)
    session.commit()
    session.refresh(obj)
    return obj


def delete_client_object(session: Session, client_id: UUID, object_id: UUID) -> bool:
    obj = session.scalar(
        select(ClientObject).where(
            ClientObject.id == object_id, ClientObject.client_id == client_id
        )
    )
    if obj is None:
        return False
    session.delete(obj)
    session.commit()
    return True
