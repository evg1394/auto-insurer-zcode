"""Storing scanned copies of client documents on disk.

Bytes live under ``data/documents`` (git-ignored), metadata in ``client_document_files``. Files are written to a
random name, so the original name never touches the filesystem, and the original name is only used in the
download header. Sizes and extensions are restricted; nothing about the file content is written to logs.
"""
from __future__ import annotations

import unicodedata
import uuid
from pathlib import Path
from urllib.parse import quote

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ClientDocument, ClientDocumentFile
from ..paths import data_path

MAX_BYTES = 20 * 1024 * 1024
ALLOWED = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}
DEFAULT_DIR = data_path("documents")


class DocumentFileError(ValueError):
    """The file cannot be stored: wrong type or too large."""


def _clean_name(name: str) -> str:
    base = Path(name or "scan").name
    base = unicodedata.normalize("NFKC", base).strip() or "scan"
    return base[:255]


def _extension(name: str) -> str:
    return Path(name).suffix.lower()


def safe_stored_name(value: str | None) -> str | None:
    """Only a plain file name is allowed; never a path, traversal or a Windows stream name."""
    if not isinstance(value, str) or not value or value in {".", ".."}:
        return None
    if any(character in value for character in "/\\\x00:"):
        return None
    if Path(value).name != value:
        return None
    return value


def stored_path(directory: Path, stored_name: str | None) -> Path | None:
    name = safe_stored_name(stored_name)
    return directory / name if name is not None else None


def open_document(session: Session, client_id: uuid.UUID, document_id: uuid.UUID) -> ClientDocument | None:
    document = session.get(ClientDocument, document_id)
    if document is None or document.client_id != client_id:
        return None
    return document


def file_of(session: Session, document_id: uuid.UUID) -> ClientDocumentFile | None:
    return session.scalar(
        select(ClientDocumentFile).where(ClientDocumentFile.document_id == document_id)
    )


def save_file(
    session: Session,
    document: ClientDocument,
    *,
    data: bytes,
    file_name: str,
    content_type: str | None = None,
    directory: Path = DEFAULT_DIR,
) -> ClientDocumentFile:
    if not data:
        raise DocumentFileError("Файл пустой.")
    if len(data) > MAX_BYTES:
        raise DocumentFileError("Файл больше 20 МБ.")
    name = _clean_name(file_name)
    extension = _extension(name)
    if extension not in ALLOWED:
        raise DocumentFileError("Можно приложить PDF, JPG, PNG или WEBP.")
    stored_name = f"{uuid.uuid4().hex}{extension}"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / stored_name
    temporary = directory / f".{stored_name}.tmp"
    temporary.write_bytes(data)
    temporary.replace(target)

    existing = file_of(session, document.id)
    if existing is not None:
        old_path = stored_path(directory, existing.stored_name)
        if old_path is not None:
            try:
                old_path.unlink()
            except FileNotFoundError:
                pass
        existing.file_name = name
        existing.stored_name = stored_name
        existing.content_type = (content_type or ALLOWED[extension]).split(";")[0].strip()
        existing.size_bytes = len(data)
        record = existing
    else:
        record = ClientDocumentFile(
            document_id=document.id,
            file_name=name,
            stored_name=stored_name,
            content_type=(content_type or ALLOWED[extension]).split(";")[0].strip(),
            size_bytes=len(data),
        )
        session.add(record)
    session.commit()
    session.refresh(record)
    return record


def read_file(
    session: Session, document_id: uuid.UUID, *, directory: Path = DEFAULT_DIR
) -> tuple[Path, ClientDocumentFile] | None:
    record = file_of(session, document_id)
    if record is None:
        return None
    path = stored_path(directory, record.stored_name)
    if path is None or not path.is_file():
        return None
    return path, record


def delete_file(session: Session, document_id: uuid.UUID, *, directory: Path = DEFAULT_DIR) -> bool:
    record = file_of(session, document_id)
    if record is None:
        return False
    path = stored_path(directory, record.stored_name)
    if path is not None:
        try:
            path.unlink()
        except FileNotFoundError:
            pass
    session.delete(record)
    session.commit()
    return True


def download_headers(record: ClientDocumentFile) -> dict[str, str]:
    ascii_name = "".join(
        character if character.isascii() and character not in '\\"' else "_"
        for character in record.file_name
    ) or "scan"
    return {
        "Content-Disposition": (
            f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(record.file_name)}"
        ),
        "X-Content-Type-Options": "nosniff",
    }
