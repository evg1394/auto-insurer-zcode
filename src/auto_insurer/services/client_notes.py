"""Agent notes on a client card: pinned first, then newest; nothing leaves the PC."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..models import Client, ClientNote
from ..schemas import ClientNoteCreate, ClientNoteUpdate


def list_client_notes(session: Session, client_id: UUID) -> list[ClientNote]:
    return list(session.scalars(
        select(ClientNote)
        .where(ClientNote.client_id == client_id)
        .order_by(ClientNote.pinned.desc(), ClientNote.created_at.desc())
    ).all())


def get_client_note(session: Session, client_id: UUID, note_id: UUID) -> ClientNote | None:
    return session.scalar(
        select(ClientNote).where(ClientNote.id == note_id, ClientNote.client_id == client_id)
    )


def _client_exists(session: Session, client_id: UUID) -> bool:
    return session.scalar(
        select(Client.id).where(Client.id == client_id, Client.archived_at.is_(None))
    ) is not None


def create_client_note(
    session: Session, client_id: UUID, data: ClientNoteCreate
) -> ClientNote | None:
    if not _client_exists(session, client_id):
        return None
    note = ClientNote(client_id=client_id, body=data.body, pinned=data.pinned)
    session.add(note)
    session.commit()
    session.refresh(note)
    return note


def update_client_note(
    session: Session, client_id: UUID, note_id: UUID, data: ClientNoteUpdate
) -> ClientNote | None:
    note = get_client_note(session, client_id, note_id)
    if note is None:
        return None
    if data.body is not None:
        note.body = data.body
    if data.pinned is not None:
        note.pinned = data.pinned
    session.commit()
    session.refresh(note)
    return note


def delete_client_note(session: Session, client_id: UUID, note_id: UUID) -> bool:
    result = session.execute(
        delete(ClientNote).where(ClientNote.id == note_id, ClientNote.client_id == client_id)
    )
    session.commit()
    return bool(result.rowcount)
