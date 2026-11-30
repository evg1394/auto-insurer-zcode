"""Full backup with document scans as one ZIP archive: the database JSON plus ``scans/``.

The JSON part is the usual one-file backup (``services/backup.py``); the files under ``scans/`` are the
stored scans of client documents (``client_document_files``, directory ``data/documents``). A scan-less
archive is an explicit choice: the UI warns about it, the file name gets the ``noscans`` suffix and the
manifest inside records the fact. Restoring handles both variants.
"""
from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ClientDocumentFile
from .backup import (
    DEFAULT_SAFETY_DIR,
    BackupError,
    _write_safety_copy,
    backup_bytes,
    preview_backup,
    restore_backup,
    validate_backup,
)
from .document_files import DEFAULT_DIR

MANIFEST = "manifest.json"
SCANS_DIR = "scans/"


class ArchiveError(ValueError):
    """The archive cannot be created or restored."""


def backup_file_name(today: date | None = None, *, with_scans: bool = True) -> str:
    suffix = "" if with_scans else "-noscans"
    return f"backup-{(today or date.today()):%Y-%m-%d}{suffix}.zip"


def build_archive(
    session: Session,
    *,
    with_scans: bool = True,
    created_at: datetime | None = None,
    documents_dir: Path = DEFAULT_DIR,
) -> bytes:
    """Zip of backup.json (+ scans/<stored_name> and manifest.json when scans are included)."""
    payload = json.loads(backup_bytes(session).decode("utf-8"))
    payload["scans"] = "included" if with_scans else "excluded"
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("backup.json", json.dumps(payload, ensure_ascii=False, indent=1))
        missing = []
        if with_scans:
            for record in session.scalars(select(ClientDocumentFile)).all():
                path = documents_dir / record.stored_name
                if not path.is_file():
                    missing.append(record.stored_name)  # reported in the manifest, never fatal
                    continue
                archive.write(path, SCANS_DIR + record.stored_name)
            archive.writestr(
                MANIFEST,
                json.dumps(
                    {
                        "format": "auto-insurer-backup-archive",
                        "version": 1,
                        "scans": "included",
                        "scans_total": total_files(payload),
                        "scans_missing": missing,
                    },
                    ensure_ascii=False,
                    indent=1,
                ),
            )
        else:
            archive.writestr(
                MANIFEST,
                json.dumps(
                    {
                        "format": "auto-insurer-backup-archive",
                        "version": 1,
                        "scans": "excluded",
                    },
                    ensure_ascii=False,
                    indent=1,
                ),
            )
    return buffer.getvalue()


def total_files(payload: dict[str, Any]) -> int:
    return len(payload.get("tables", {}).get("client_document_files", []))


def read_archive(data: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (backup payload, manifest) or raise BackupError with a Russian explanation."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, EOFError):
        raise BackupError("Это не ZIP-архив резервной копии Auto Insurer.") from None
    if "backup.json" not in archive.namelist():
        raise BackupError("В архиве нет файла backup.json — это не резервная копия Auto Insurer.")
    try:
        payload = json.loads(archive.read("backup.json").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BackupError("Файл backup.json внутри архива испорчен.") from None
    manifest: dict[str, Any] = {}
    if MANIFEST in archive.namelist():
        try:
            manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            manifest = {}
    return payload, manifest


def archive_preview(session: Session, data: bytes) -> dict[str, Any]:
    """What the archive contains; reuses the JSON preview and adds the scans line."""
    try:
        payload, manifest = read_archive(data)
    except BackupError as error:
        return {"ok": False, "errors": [str(error)]}
    errors = validate_backup(payload)
    if errors:
        return {"ok": False, "errors": errors}

    result = preview_backup(session, payload)
    scans = manifest.get("scans") or payload.get("scans")
    if scans == "excluded":
        result["warnings"].append(
            "В этой копии нет сканов документов — файлы на диске останутся без изменений."
        )
    elif scans == "included":
        result["scans_count"] = total_files(payload)
    return result


def restore_archive(
    session: Session,
    data: bytes,
    *,
    documents_dir: Path = DEFAULT_DIR,
    safety_dir: Path | None = DEFAULT_SAFETY_DIR,
) -> dict[str, Any]:
    """Restore the database from the archive and unpack the scans; one safety copy first."""
    payload, manifest = read_archive(data)
    errors = validate_backup(payload)
    if errors:
        raise BackupError(" ".join(errors))
    scans_included = (manifest.get("scans") or payload.get("scans")) != "excluded"
    scan_files: dict[str, bytes] = {}
    if scans_included:
        archive = zipfile.ZipFile(io.BytesIO(data))
        scan_files = {
            name[len(SCANS_DIR):]: archive.read(name)
            for name in archive.namelist()
            if name.startswith(SCANS_DIR) and not name.endswith("/")
        }
    # The safety copy holds the database only; a restore never deletes scan files that are already on disk.
    safety_path: Path | None = None
    if safety_dir is not None:
        try:
            safety_path = _write_safety_copy(session, safety_dir)
        except OSError:
            logging.getLogger(__name__).exception("Could not write the safety copy")
            raise BackupError(
                "Не удалось сохранить страховочную копию текущих данных, восстановление отменено."
            ) from None
    result = restore_backup(session, payload, safety_dir=None)
    restored_scans = 0
    if scans_included:
        try:
            documents_dir.mkdir(parents=True, exist_ok=True)
            for stored_name, blob in scan_files.items():
                target = documents_dir / Path(stored_name).name
                target.write_bytes(blob)
                restored_scans += 1
        except OSError:
            logging.getLogger(__name__).exception("Could not unpack the scans")
    return {
        "restored": result["restored"],
        "safety_copy": str(safety_path) if safety_path else None,
        "scans_included": scans_included,
        "scans_restored": restored_scans,
    }
