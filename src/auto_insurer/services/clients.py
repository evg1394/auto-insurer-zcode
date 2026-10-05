from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientContact
from ..schemas import ClientCreate, ClientPhoneMatch, ClientUpdate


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


def find_phone_matches(
    session: Session,
    digits: str,
    exclude_client_id: UUID | None = None,
    limit: int = 10,
) -> list[ClientPhoneMatch]:
    digits = "".join(character for character in digits if character.isdigit())
    if digits.startswith("7") and len(digits) == 11:
        digits = digits[1:]
    if len(digits) < 4:
        return []

    normalized_phone = func.regexp_replace(ClientContact.value, "[^0-9]", "", "g")
    local_pattern = f"7{digits}%"
    legacy_pattern = f"8{digits}%"

    statement = (
        select(Client.id, Client.last_name, Client.first_name, Client.middle_name, ClientContact.value)
        .join(ClientContact, ClientContact.client_id == Client.id)
        .where(
            Client.archived_at.is_(None),
            ClientContact.archived_at.is_(None),
            ClientContact.contact_type == "phone",
            ClientContact.purpose == "insurance",
            or_(normalized_phone.like(local_pattern), normalized_phone.like(legacy_pattern)),
        )
        .order_by(Client.last_name, Client.first_name, Client.middle_name)
        .limit(limit)
    )
    if exclude_client_id is not None:
        statement = statement.where(Client.id != exclude_client_id)

    matches = []
    for client_id, last_name, first_name, middle_name, phone in session.execute(statement):
        name = " ".join(part for part in (last_name, first_name, middle_name) if part).strip()
        matches.append(ClientPhoneMatch(id=client_id, name=name or "Без имени", phone=phone))
    return matches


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
