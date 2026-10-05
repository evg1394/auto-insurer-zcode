from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientContact
from ..schemas import ClientCreate, ClientUpdate


def list_clients(session: Session, limit: int = 100) -> list[Client]:
    statement = (
        select(Client)
        .where(Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
        .order_by(Client.last_name, Client.first_name, Client.created_at.desc())
        .limit(limit)
    )
    return list(session.scalars(statement).all())


def get_client(session: Session, client_id: UUID) -> Client | None:
    statement = (
        select(Client)
        .where(Client.id == client_id, Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
    )
    return session.scalar(statement)


def _apply_client_data(client: Client, data: ClientCreate | ClientUpdate) -> None:
    client.client_type = data.client_type
    client.last_name = data.last_name
    client.first_name = data.first_name
    client.middle_name = data.middle_name
    client.birth_date = data.birth_date
    client.gender = data.gender
    client.organization_name = data.organization_name
    client.tax_id = data.tax_id
    client.comment = data.comment


def _replace_contacts(client: Client, data: ClientCreate | ClientUpdate) -> None:
    client.contacts.clear()
    client.contacts.extend(ClientContact(**contact.model_dump()) for contact in data.contacts)


def create_client(session: Session, data: ClientCreate) -> Client:
    client = Client()
    _apply_client_data(client, data)
    _replace_contacts(client, data)
    session.add(client)
    session.commit()
    return get_client(session, client.id)


def update_client(session: Session, client_id: UUID, data: ClientUpdate) -> Client | None:
    client = get_client(session, client_id)
    if client is None:
        return None
    _apply_client_data(client, data)
    _replace_contacts(client, data)
    session.commit()
    return get_client(session, client.id)
