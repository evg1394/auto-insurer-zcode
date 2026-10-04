from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientContact
from ..schemas import ClientCreate


def list_clients(session: Session, limit: int = 100) -> list[Client]:
    statement = (
        select(Client)
        .where(Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
        .order_by(Client.last_name, Client.first_name, Client.created_at.desc())
        .limit(limit)
    )
    return list(session.scalars(statement).all())


def get_client(session: Session, client_id):
    statement = (
        select(Client)
        .where(Client.id == client_id, Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
    )
    return session.scalar(statement)


def create_client(session: Session, data: ClientCreate) -> Client:
    client = Client(
        client_type=data.client_type,
        last_name=data.last_name,
        first_name=data.first_name,
        middle_name=data.middle_name,
        birth_date=data.birth_date,
        organization_name=data.organization_name,
        tax_id=data.tax_id,
        comment=data.comment,
    )
    client.contacts = [ClientContact(**contact.model_dump()) for contact in data.contacts]
    session.add(client)
    session.commit()
    session.refresh(client)
    return get_client(session, client.id)
