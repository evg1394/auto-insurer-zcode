from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from ..models import Client, ClientAddress
from ..schemas import ClientAddressCreate


def list_client_addresses(session: Session, client_id: UUID) -> list[ClientAddress]:
    return list(session.scalars(
        select(ClientAddress).where(ClientAddress.client_id == client_id)
        .order_by(ClientAddress.is_current.desc(), ClientAddress.created_at.desc())
    ).all())


def create_client_address(
    session: Session, client_id: UUID, data: ClientAddressCreate
) -> ClientAddress | None:
    if session.get(Client, client_id) is None:
        return None
    values = data.model_dump()
    if values["is_current"]:
        session.execute(
            update(ClientAddress).where(
                ClientAddress.client_id == client_id, ClientAddress.is_current.is_(True)
            ).values(is_current=False)
        )
    address = ClientAddress(client_id=client_id, **values)
    session.add(address)
    session.commit()
    session.refresh(address)
    return address


def update_client_address(
    session: Session, client_id: UUID, address_id: UUID, data: ClientAddressCreate
) -> ClientAddress | None:
    address = session.scalar(select(ClientAddress).where(
        ClientAddress.id == address_id, ClientAddress.client_id == client_id
    ))
    if address is None:
        return None
    values = data.model_dump()
    if values["is_current"]:
        session.execute(
            update(ClientAddress).where(
                ClientAddress.client_id == client_id,
                ClientAddress.id != address_id,
                ClientAddress.is_current.is_(True),
            ).values(is_current=False)
        )
    for key, value in values.items():
        setattr(address, key, value)
    session.commit()
    session.refresh(address)
    return address


def delete_client_address(session: Session, client_id: UUID, address_id: UUID) -> bool:
    address = session.scalar(select(ClientAddress).where(
        ClientAddress.id == address_id, ClientAddress.client_id == client_id
    ))
    if address is None:
        return False
    session.delete(address)
    session.commit()
    return True
