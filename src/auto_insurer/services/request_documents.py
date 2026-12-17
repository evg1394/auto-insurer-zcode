from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.orm import Session

from ..models import (
    Client,
    ClientDocument,
    InsuranceRequest,
    InsuredObject,
    RequestDocumentSelection,
    RequestObject,
    RequestParticipant,
)


def _applicable_documents(session: Session, request_id: UUID) -> list[ClientDocument] | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None

    client_ids = {request.client_id}
    client_ids.update(
        session.scalars(
            select(RequestParticipant.client_id).where(
                RequestParticipant.request_id == request_id,
                RequestParticipant.ended_at.is_(None),
            )
        ).all()
    )
    vehicle_ids = set(
        session.scalars(
            select(InsuredObject.vehicle_id)
            .join(RequestObject, RequestObject.insured_object_id == InsuredObject.id)
            .where(
                RequestObject.request_id == request_id,
                InsuredObject.vehicle_id.is_not(None),
                InsuredObject.archived_at.is_(None),
            )
        ).all()
    )
    query = select(ClientDocument).where(ClientDocument.client_id.in_(client_ids))
    if vehicle_ids:
        query = query.where(
            or_(
                ClientDocument.vehicle_id.is_(None),
                ClientDocument.vehicle_id.in_(vehicle_ids),
            )
        )
    else:
        query = query.where(ClientDocument.vehicle_id.is_(None))
    return list(
        session.scalars(
            query.order_by(
                ClientDocument.is_current.desc(),
                ClientDocument.document_type,
                ClientDocument.title,
                ClientDocument.created_at.desc(),
            )
        ).all()
    )


def list_request_document_options(session: Session, request_id: UUID) -> list[dict] | None:
    documents = _applicable_documents(session, request_id)
    if documents is None:
        return None
    selected_ids = set(
        session.scalars(
            select(RequestDocumentSelection.client_document_id).where(
                RequestDocumentSelection.request_id == request_id
            )
        ).all()
    )
    clients = {
        client.id: client
        for client in session.scalars(
            select(Client).where(Client.id.in_({document.client_id for document in documents}))
        ).all()
    } if documents else {}
    return [
        {
            "id": document.id,
            "client_id": document.client_id,
            "client_name": " ".join(
                part for part in (
                    clients[document.client_id].last_name,
                    clients[document.client_id].first_name,
                    clients[document.client_id].middle_name,
                ) if part
            ).strip() or "Без имени",
            "vehicle_id": document.vehicle_id,
            "document_type": document.document_type,
            "title": document.title,
            "series": document.series,
            "number": document.number,
            "department_code": document.department_code,
            "issued_by": document.issued_by,
            "issue_date": document.issue_date,
            "expiry_date": document.expiry_date,
            "notes": document.notes,
            "is_current": document.is_current,
            "selected": document.id in selected_ids,
        }
        for document in documents
    ]


def replace_request_document_selections(
    session: Session, request_id: UUID, selected_document_ids: list[UUID], *, commit: bool = True
) -> list[dict] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    unique_ids = set(selected_document_ids)
    if len(unique_ids) != len(selected_document_ids):
        raise ValueError("Один документ нельзя выбрать несколько раз.")
    applicable = _applicable_documents(session, request_id)
    if applicable is None:
        return None
    applicable_ids = {document.id for document in applicable}
    if not unique_ids.issubset(applicable_ids):
        raise ValueError(
            "Можно выбрать только документы участников задачи и документы выбранного транспортного средства."
        )

    session.execute(
        delete(RequestDocumentSelection).where(
            RequestDocumentSelection.request_id == request_id
        )
    )
    session.add_all(
        RequestDocumentSelection(request_id=request_id, client_document_id=document_id)
        for document_id in sorted(unique_ids, key=str)
    )
    if commit:
        session.commit()
    else:
        session.flush()
    return list_request_document_options(session, request_id)
