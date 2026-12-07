from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from ..models import (
    Client,
    ClientContact,
    ClientRelationship,
    ClientVehicleLink,
    Vehicle,
)
from ..schemas import (
    ClientCreate,
    ClientPhoneMatch,
    ClientRelationshipCreate,
    ClientRelationshipRead,
    ClientSearchResult,
    ClientUpdate,
)
from .activity import record_event


def list_clients(
    session: Session, limit: int | None = 100, q: str | None = None
) -> list[Client]:
    statement = (
        select(Client)
        .where(Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
        .order_by(Client.last_name, Client.first_name, Client.created_at.desc())
    )
    if limit is not None:
        statement = statement.limit(limit)
    query = (q or "").strip()
    if query:
        like = f"%{query}%"
        statement = (
            statement.outerjoin(ClientContact, ClientContact.client_id == Client.id)
            .where(
                or_(
                    Client.last_name.ilike(like),
                    Client.first_name.ilike(like),
                    Client.middle_name.ilike(like),
                    Client.organization_name.ilike(like),
                    ClientContact.value.ilike(like),
                )
            )
            .distinct()
        )
    return list(session.scalars(statement).all())


def get_client(session: Session, client_id: UUID) -> Client | None:
    statement = (
        select(Client)
        .where(Client.id == client_id, Client.archived_at.is_(None))
        .options(selectinload(Client.contacts))
    )
    return session.scalar(statement)


def search_clients(
    session: Session,
    query: str,
    limit: int = 20,
) -> list[ClientSearchResult]:
    raw_query = query.strip()
    if not raw_query:
        return []

    digits_query = "".join(character for character in raw_query if character.isdigit())
    if len(digits_query) == 11 and digits_query[0] in {"7", "8"}:
        digits_query = digits_query[1:]
    normalized_query = "".join(raw_query.upper().split())
    compact_query = "".join(raw_query.split())
    plate_query = normalized_query.translate(str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ"))

    name_expr = func.concat_ws(" ", Client.last_name, Client.first_name, Client.middle_name)
    phone_expr = func.regexp_replace(ClientContact.value, "[^0-9]", "", "g")
    plate_expr = func.translate(
        func.upper(func.regexp_replace(Vehicle.registration_number, "\\s+", "", "g")),
        "ABEKMHOPCTYX",
        "АВЕКМНОРСТУХ",
    )
    vin_expr = func.upper(Vehicle.vin)
    email_contact = aliased(ClientContact)
    passport_expr = func.replace(
        func.concat_ws(" ", Client.passport_series, Client.passport_number), " ", ""
    )

    conditions = [name_expr.ilike(f"%{raw_query}%")]
    if len(digits_query) >= 4:
        conditions.append(
            or_(
                phone_expr.like(f"%{digits_query}%"),
                phone_expr.like(f"%7{digits_query}%"),
                phone_expr.like(f"%8{digits_query}%"),
            )
        )
    if len(normalized_query) >= 3:
        conditions.extend(
            [
                vin_expr.like(f"%{normalized_query}%"),
                plate_expr.like(f"%{plate_query}%"),
            ]
        )
    if "@" in raw_query or len(raw_query) >= 5:
        conditions.append(email_contact.value.ilike(f"%{raw_query}%"))
    if len(compact_query) >= 6:
        conditions.append(passport_expr.like(f"%{compact_query}%"))

    statement = (
        select(
            Client.id,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
            ClientContact.value,
            Vehicle.vin,
            Vehicle.registration_number,
            email_contact.value,
            func.concat_ws(" ", Client.passport_series, Client.passport_number),
        )
        .select_from(Client)
        .outerjoin(
            ClientContact,
            (ClientContact.client_id == Client.id)
            & ClientContact.archived_at.is_(None)
            & (ClientContact.contact_type == "phone"),
        )
        .outerjoin(
            ClientVehicleLink,
            ClientVehicleLink.client_id == Client.id,
        )
        .outerjoin(
            Vehicle,
            (Vehicle.id == ClientVehicleLink.vehicle_id) & Vehicle.archived_at.is_(None),
        )
        .outerjoin(
            email_contact,
            (email_contact.client_id == Client.id)
            & email_contact.archived_at.is_(None)
            & (email_contact.contact_type == "email"),
        )
        .where(Client.archived_at.is_(None), or_(*conditions))
        .limit(limit * 10)
    )

    grouped: dict[UUID, ClientSearchResult] = {}
    for (
        client_id,
        last_name,
        first_name,
        middle_name,
        phone,
        vin,
        registration_number,
        email,
        passport,
    ) in session.execute(statement):
        name = " ".join(
            part for part in (last_name, first_name, middle_name) if part
        ).strip() or "Без имени"

        match_type: str | None = None
        match_value: str | None = None

        if raw_query and raw_query.casefold() in name.casefold():
            match_type, match_value = "Фамилия / имя", name

        if phone:
            phone_digits = "".join(character for character in phone if character.isdigit())
            phone_match = (
                len(digits_query) >= 4
                and (
                    digits_query in phone_digits
                    or (phone_digits.startswith("7") and digits_query in phone_digits[1:])
                    or (phone_digits.startswith("8") and digits_query in phone_digits[1:])
                )
            )
            if phone_match and match_type is None:
                match_type, match_value = "Телефон", phone

        if (
            email
            and match_type is None
            and ("@" in raw_query or len(raw_query) >= 5)
            and raw_query.casefold() in email.casefold()
        ):
            match_type, match_value = "E-mail", email

        if (
            passport
            and match_type is None
            and len(compact_query) >= 6
            and compact_query in "".join(passport.split())
        ):
            match_type, match_value = "Паспорт", passport

        if vin and len(normalized_query) >= 3 and normalized_query in vin.upper() and match_type is None:
            match_type, match_value = "VIN", vin

        if registration_number:
            stored_plate = "".join(registration_number.upper().split()).translate(
                str.maketrans("ABEKMHOPCTYX", "АВЕКМНОРСТУХ")
            )
            if (
                len(normalized_query) >= 3
                and plate_query in stored_plate
                and match_type is None
            ):
                match_type, match_value = "ГРЗ", registration_number

        if match_type is None:
            continue

        grouped.setdefault(
            client_id,
            ClientSearchResult(
                id=client_id,
                name=name,
                match_type=match_type,
                match_value=match_value or "",
            ),
        )
        if len(grouped) >= limit:
            break

    return list(grouped.values())[:limit]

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
    client.passport_series = data.passport_series
    client.passport_number = data.passport_number
    client.passport_issue_date = data.passport_issue_date
    client.passport_issued_by = data.passport_issued_by
    client.passport_department_code = data.passport_department_code
    client.is_nonresident = data.is_nonresident
    client.organization_name = data.organization_name
    client.legal_form = data.legal_form
    client.tax_id = data.tax_id
    client.is_sole_proprietor = data.is_sole_proprietor
    client.snils = data.snils
    client.comment = data.comment


def _replace_contacts(client: Client, data: ClientCreate | ClientUpdate) -> None:
    client.contacts.clear()
    client.contacts.extend(ClientContact(**contact.model_dump()) for contact in data.contacts)


def create_client(session: Session, data: ClientCreate) -> Client:
    client = Client()
    _apply_client_data(client, data)
    _replace_contacts(client, data)
    session.add(client)
    session.flush()
    record_event(
        session, "client.created",
        entity_type="client", entity_id=client.id, client_id=client.id,
        title=client_display_name(client),
    )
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


def client_display_name(client: Client) -> str:
    if getattr(client, "client_type", "person") == "organization":
        return client.organization_name or "Без имени"
    name = " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip()
    return name or "Без имени"


def list_client_relationships(
    session: Session, client_id: UUID
) -> list[ClientRelationshipRead]:
    other_client_id = case(
        (ClientRelationship.client_id == client_id, ClientRelationship.related_client_id),
        else_=ClientRelationship.client_id,
    )
    statement = (
        select(ClientRelationship, Client)
        .join(Client, Client.id == other_client_id)
        .where(
            or_(
                ClientRelationship.client_id == client_id,
                ClientRelationship.related_client_id == client_id,
            ),
            Client.archived_at.is_(None),
        )
        .order_by(Client.last_name, Client.first_name)
    )
    return [
        ClientRelationshipRead(
            id=relationship.id,
            related_client_id=related_client.id,
            related_client_name=client_display_name(related_client),
            relationship_type=relationship.relationship_type,
            created_at=relationship.created_at,
        )
        for relationship, related_client in session.execute(statement)
    ]


def add_client_relationship(
    session: Session, client_id: UUID, data: ClientRelationshipCreate
) -> ClientRelationshipRead:
    if client_id == data.related_client_id:
        raise ValueError("Клиент не может быть связан сам с собой.")

    client = get_client(session, client_id)
    related_client = get_client(session, data.related_client_id)
    if client is None or related_client is None:
        raise LookupError("Client not found")

    first_id, second_id = sorted((client_id, data.related_client_id), key=str)
    existing = session.scalar(
        select(ClientRelationship).where(
            ClientRelationship.client_id == first_id,
            ClientRelationship.related_client_id == second_id,
            ClientRelationship.relationship_type == data.relationship_type,
        )
    )
    if existing:
        return ClientRelationshipRead(
            id=existing.id,
            related_client_id=related_client.id,
            related_client_name=client_display_name(related_client),
            relationship_type=existing.relationship_type,
            created_at=existing.created_at,
        )

    relationship = ClientRelationship(
        client_id=first_id,
        related_client_id=second_id,
        relationship_type=data.relationship_type,
    )
    session.add(relationship)
    session.commit()
    session.refresh(relationship)
    return ClientRelationshipRead(
        id=relationship.id,
        related_client_id=related_client.id,
        related_client_name=client_display_name(related_client),
        relationship_type=relationship.relationship_type,
        created_at=relationship.created_at,
    )


def delete_client_relationship(
    session: Session, client_id: UUID, relationship_id: UUID
) -> bool:
    relationship = session.scalar(
        select(ClientRelationship).where(
            ClientRelationship.id == relationship_id,
            or_(
                ClientRelationship.client_id == client_id,
                ClientRelationship.related_client_id == client_id,
            ),
        )
    )
    if relationship is None:
        return False
    session.delete(relationship)
    session.commit()
    return True


def archive_client(session: Session, client_id: UUID) -> bool:
    client = get_client(session, client_id)
    if client is None:
        return False
    client.archived_at = datetime.now(UTC)
    session.commit()
    return True


def list_archived_clients(session: Session, limit: int = 100) -> list[Client]:
    """Clients hidden by «Удалить карточку» — the trash, restorable from the data page."""
    statement = (
        select(Client)
        .where(Client.archived_at.is_not(None))
        .order_by(Client.archived_at.desc())
        .limit(limit)
    )
    return list(session.scalars(statement).all())


def restore_client(session: Session, client_id: UUID) -> bool:
    client = session.get(Client, client_id)
    if client is None or client.archived_at is None:
        return False
    client.archived_at = None
    session.commit()
    return True
