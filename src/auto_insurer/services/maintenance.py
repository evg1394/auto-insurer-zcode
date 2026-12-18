"""Danger-zone operations: bulk deletion with an automatic safety copy first.

These functions are called only from `/settings/data` after an explicit confirmation. Every destructive action
writes a full JSON backup to `data/backups` before touching the database; if that copy cannot be written, the
action is refused. Configuration (integration settings, message templates, import profiles) survives the full
reset of business data.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..db import Base
from ..models import (
    ActivityEvent,
    Client,
    ClientContact,
    ClientDocument,
    ClientDocumentFile,
    InsuranceRequest,
    IssuedPolicy,
    RequestDocumentSelection,
    RequestParticipant,
    Task,
)
from ..paths import data_path
from .backup import DEFAULT_SAFETY_DIR, build_backup
from .document_files import stored_path

logger = logging.getLogger(__name__)

CONFIRM_PHRASE = "УДАЛИТЬ"
PRESERVED_ON_RESET = ("integration_settings", "message_templates", "import_profiles")
DOCUMENT_FILES_DIR = data_path("documents")
IMPORT_TEMP_DIR = data_path("imports")


class MaintenanceError(ValueError):
    """The action cannot be performed safely."""


def write_safety_copy(
    session: Session, *, directory: Path = DEFAULT_SAFETY_DIR
) -> Path:
    """A full JSON backup before a destructive action; refusing to delete without it."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
        path = directory / f"before-danger-{stamp}.json"
        path.write_text(
            json.dumps(build_backup(session), ensure_ascii=False, indent=1), encoding="utf-8"
        )
    except OSError as error:
        logger.exception("Could not write the safety copy before a destructive action")
        raise MaintenanceError(
            "Не удалось сохранить страховочную копию, действие отменено."
        ) from error
    return path


def _count(session: Session, model: type) -> int:
    return int(session.scalar(select(func.count()).select_from(model)) or 0)


def _unlink_files(stored_names: list[str], directory: Path = DOCUMENT_FILES_DIR) -> int:
    removed = 0
    for name in stored_names:
        path = stored_path(directory, name)
        if path is None:
            logger.warning("Could not remove unsafe document file name %r", name)
            continue
        try:
            path.unlink()
            removed += 1
        except FileNotFoundError:
            continue
        except OSError:
            logger.warning("Could not remove document file %s", name)
    return removed


def _document_files(session: Session, document_ids: list[UUID] | None = None) -> list[str]:
    statement = select(ClientDocumentFile.stored_name)
    if document_ids is not None:
        if not document_ids:
            return []
        statement = statement.where(ClientDocumentFile.document_id.in_(document_ids))
    return list(session.scalars(statement).all())


def delete_all_tasks(session: Session) -> dict[str, object]:
    safety = write_safety_copy(session)
    deleted = _count(session, Task)
    session.execute(delete(Task))
    session.commit()
    return {"deleted": deleted, "safety_copy": str(safety)}


def delete_all_requests(session: Session) -> dict[str, object]:
    safety = write_safety_copy(session)
    open_tasks = session.scalars(
        select(Task).where(
            Task.request_id.is_not(None),
            Task.status.in_(("open", "in_progress")),
        )
    ).all()
    for task in open_tasks:
        task.status = "cancelled"
        task.completed_at = datetime.now(UTC)
    deleted = _count(session, InsuranceRequest)
    session.execute(delete(InsuranceRequest))
    session.commit()
    return {"deleted": deleted, "safety_copy": str(safety)}


def delete_all_documents(session: Session) -> dict[str, object]:
    safety = write_safety_copy(session)
    document_ids = list(session.scalars(select(ClientDocument.id)).all())
    stored_names = _document_files(session, document_ids)
    session.execute(
        delete(RequestDocumentSelection).where(
            RequestDocumentSelection.client_document_id.in_(document_ids)
        )
    )
    session.execute(delete(ClientDocument))
    session.commit()
    files_removed = _unlink_files(stored_names)
    return {
        "documents": len(document_ids),
        "files": files_removed,
        "safety_copy": str(safety),
    }


def _client_ids(session: Session, client_ids: list[UUID] | None) -> list[UUID]:
    if client_ids is None:
        return list(session.scalars(select(Client.id)).all())
    existing = set(session.scalars(select(Client.id).where(Client.id.in_(client_ids))).all())
    return [client_id for client_id in client_ids if client_id in existing]


def delete_clients(session: Session, client_ids: list[UUID] | None = None) -> dict[str, object]:
    """Hard-delete the given clients (or all) with their requests, policies, documents and files."""
    safety = write_safety_copy(session)
    ids = _client_ids(session, client_ids)
    if not ids:
        return {"clients": 0, "requests": 0, "policies": 0, "tasks": 0, "documents": 0, "files": 0,
                "safety_copy": str(safety)}

    request_ids = list(
        session.scalars(select(InsuranceRequest.id).where(InsuranceRequest.client_id.in_(ids))).all()
    )
    document_ids = list(
        session.scalars(select(ClientDocument.id).where(ClientDocument.client_id.in_(ids))).all()
    )
    stored_names = _document_files(session, document_ids)
    policy_ids = list(
        session.scalars(select(IssuedPolicy.id).where(IssuedPolicy.client_id.in_(ids))).all()
    )
    task_ids = list(
        session.scalars(select(Task.id).where(Task.client_id.in_(ids))).all()
    )

    # Rows that reference the clients or their documents/requests but are not removed by a cascade.
    session.execute(
        delete(RequestParticipant).where(RequestParticipant.client_id.in_(ids))
    )
    if document_ids:
        session.execute(
            delete(RequestDocumentSelection).where(
                RequestDocumentSelection.client_document_id.in_(document_ids)
            )
        )
    session.execute(delete(InsuranceRequest).where(InsuranceRequest.client_id.in_(ids)))
    session.execute(delete(IssuedPolicy).where(IssuedPolicy.client_id.in_(ids)))
    session.execute(delete(Task).where(Task.client_id.in_(ids)))
    session.execute(delete(ActivityEvent).where(ActivityEvent.client_id.in_(ids)))
    session.execute(delete(ClientContact).where(ClientContact.client_id.in_(ids)))
    session.execute(delete(Client).where(Client.id.in_(ids)))
    session.commit()

    files_removed = _unlink_files(stored_names)
    _delete_orphan_vehicles(session)
    return {
        "clients": len(ids),
        "requests": len(request_ids),
        "policies": len(policy_ids),
        "tasks": len(task_ids),
        "documents": len(document_ids),
        "files": files_removed,
        "safety_copy": str(safety),
    }


def _delete_orphan_vehicles(session: Session) -> int:
    """Remove cars left without a client link and not used by any insured object."""
    result = session.execute(
        text(
            "DELETE FROM vehicles WHERE id NOT IN (SELECT vehicle_id FROM client_vehicle_links) "
            "AND id NOT IN (SELECT vehicle_id FROM insured_objects WHERE vehicle_id IS NOT NULL)"
        )
    )
    session.commit()
    return int(result.rowcount or 0)


def reset_all(session: Session) -> dict[str, object]:
    """Wipe all business data; integrations, message templates and import profiles stay."""
    safety = write_safety_copy(session)
    stored_names = _document_files(session)
    counts: dict[str, int] = {}
    for table in reversed(Base.metadata.sorted_tables):
        if table.name in PRESERVED_ON_RESET:
            continue
        result = session.execute(delete(table))
        counts[table.name] = int(result.rowcount or 0)
    session.commit()
    files_removed = _unlink_files(stored_names)
    for temporary in IMPORT_TEMP_DIR.glob("*"):
        try:
            temporary.unlink()
        except OSError:
            logger.warning("Could not remove the temporary import file %s", temporary.name)
    return {
        "counts": counts,
        "total": sum(counts.values()),
        "files": files_removed,
        "safety_copy": str(safety),
    }
