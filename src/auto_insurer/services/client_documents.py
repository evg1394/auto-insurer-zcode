from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientDocument, ClientVehicleLink
from ..schemas import ClientDocumentCreate


def list_client_documents(session: Session, client_id: UUID) -> list[ClientDocument]:
    return list(session.scalars(
        select(ClientDocument)
        .options(selectinload(ClientDocument.file))
        .where(ClientDocument.client_id == client_id)
        .order_by(ClientDocument.is_current.desc(), ClientDocument.document_type, ClientDocument.created_at.desc())
    ).all())


def get_client_document(
    session: Session, client_id: UUID, document_id: UUID
) -> ClientDocument | None:
    return session.scalar(
        select(ClientDocument)
        .options(selectinload(ClientDocument.file))
        .where(ClientDocument.id == document_id, ClientDocument.client_id == client_id)
    )


def _validate_vehicle_link(session: Session, client_id: UUID, data: ClientDocumentCreate) -> None:
    if data.vehicle_id is None:
        return
    linked = session.scalar(select(ClientVehicleLink.id).where(
        ClientVehicleLink.client_id == client_id,
        ClientVehicleLink.vehicle_id == data.vehicle_id,
    ))
    if linked is None:
        raise ValueError("Автомобиль не связан с этим клиентом.")


def _replace_current_document(
    session: Session, client_id: UUID, data: ClientDocumentCreate, exclude_id: UUID | None = None
) -> None:
    if not data.is_current:
        return
    statement = update(ClientDocument).where(
        ClientDocument.client_id == client_id,
        ClientDocument.document_type == data.document_type,
        ClientDocument.is_current.is_(True),
    )
    if data.vehicle_id is None:
        statement = statement.where(ClientDocument.vehicle_id.is_(None))
    else:
        statement = statement.where(ClientDocument.vehicle_id == data.vehicle_id)
    if exclude_id is not None:
        statement = statement.where(ClientDocument.id != exclude_id)
    session.execute(statement.values(is_current=False))


def create_client_document(
    session: Session, client_id: UUID, data: ClientDocumentCreate
) -> ClientDocument | None:
    client = session.scalar(select(Client).where(
        Client.id == client_id, Client.archived_at.is_(None)
    ))
    if client is None:
        return None
    _validate_vehicle_link(session, client_id, data)
    _replace_current_document(session, client_id, data)
    document = ClientDocument(client_id=client_id, **data.model_dump())
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def update_client_document(
    session: Session, client_id: UUID, document_id: UUID, data: ClientDocumentCreate
) -> ClientDocument | None:
    document = get_client_document(session, client_id, document_id)
    if document is None:
        return None
    _validate_vehicle_link(session, client_id, data)
    _replace_current_document(session, client_id, data, exclude_id=document_id)
    for key, value in data.model_dump().items():
        setattr(document, key, value)
    session.commit()
    session.refresh(document)
    return document
