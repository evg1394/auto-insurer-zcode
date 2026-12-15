"""Storage overview and safe garbage cleanup for the «Данные» page."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..models import Client, ClientDocumentFile, DeletedItem, IdempotencyKey
from .backup import DEFAULT_SAFETY_DIR
from .idempotency import cleanup as cleanup_idempotency
from .imports import IMPORT_DIR, cleanup_imports
from .maintenance import DOCUMENT_FILES_DIR, write_safety_copy
from .stale_calculations import cleanup_stale_calculations

TRASH_RETENTION_DAYS = 30
IMPORT_RETENTION_HOURS = 24


def _dir_stats(directory: Path) -> dict[str, int]:
    files = 0
    total = 0
    if directory.exists():
        for path in directory.iterdir():
            if not path.is_file():
                continue
            try:
                total += path.stat().st_size
                files += 1
            except OSError:
                continue
    return {"files": files, "bytes": total}


def _orphaned_documents(session: Session, directory: Path) -> dict[str, int]:
    """Files in data/documents that no ClientDocumentFile row points at."""
    if not directory.exists():
        return {"files": 0, "bytes": 0}
    referenced = set(session.scalars(select(ClientDocumentFile.stored_name)).all())
    files = 0
    total = 0
    for path in directory.iterdir():
        if not path.is_file() or path.name in referenced:
            continue
        try:
            total += path.stat().st_size
            files += 1
        except OSError:
            continue
    return {"files": files, "bytes": total}


def _database_bytes(session: Session) -> int:
    bind = session.get_bind() if hasattr(session, "get_bind") else None
    dialect = getattr(getattr(bind, "dialect", None), "name", None)
    if dialect == "sqlite":
        page_count = session.scalar(text("PRAGMA page_count")) or 0
        page_size = session.scalar(text("PRAGMA page_size")) or 0
        return int(page_count) * int(page_size)
    return int(session.scalar(text("SELECT pg_database_size(current_database())")) or 0)


def storage_overview(
    session: Session,
    *,
    documents_dir: Path = DOCUMENT_FILES_DIR,
    backups_dir: Path = DEFAULT_SAFETY_DIR,
    imports_dir: Path = IMPORT_DIR,
) -> dict[str, object]:
    database_bytes = _database_bytes(session)
    return {
        "database_bytes": database_bytes,
        "documents": _dir_stats(documents_dir),
        "backups": _dir_stats(backups_dir),
        "imports": _dir_stats(imports_dir),
        "orphaned_documents": _orphaned_documents(session, documents_dir),
        "trash_clients": int(
            session.scalar(
                select(func.count())
                .select_from(Client)
                .where(Client.archived_at.is_not(None))
            )
            or 0
        ),
        "trash_items": int(
            session.scalar(select(func.count()).select_from(DeletedItem)) or 0
        ),
        "idempotency_keys": int(
            session.scalar(select(func.count()).select_from(IdempotencyKey)) or 0
        ),
    }


def cleanup_garbage(session: Session, *, today=None) -> dict[str, object]:
    """Remove stale calculations, old idempotency keys, import temp files and old trash rows."""
    safety = write_safety_copy(session)
    stale = cleanup_stale_calculations(session, today=today)
    keys = cleanup_idempotency(session)
    cleanup_imports(IMPORT_RETENTION_HOURS)
    cutoff = datetime.now(UTC) - timedelta(days=TRASH_RETENTION_DAYS)
    result = session.execute(
        delete(DeletedItem).where(DeletedItem.deleted_at < cutoff)
    )
    session.commit()
    return {
        "stale_attempts": stale["deleted_attempts"],
        "stale_marked": stale["marked_for_recalculation"],
        "idempotency_keys": keys,
        "trash_items": int(result.rowcount or 0),
        "safety_copy": str(safety),
    }
