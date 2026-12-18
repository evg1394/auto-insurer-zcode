"""Full backup with document scans as one ZIP archive: the database JSON plus ``scans/``.

The JSON part is the usual one-file backup (``services/backup.py``); the files under ``scans/`` are the
stored scans of client documents (``client_document_files``, directory ``data/documents``). A scan-less
archive is an explicit choice: the UI warns about it, the file name gets the ``noscans`` suffix and the
manifest inside records the fact. Restoring handles both variants.

The archive is validated before anything changes. Scan paths must be plain file names under ``scans/``
(no traversal, no absolute paths, no backslashes). Scans are extracted into a staging directory and swapped
in with rollback, so a failed restore does not leave the database and the scan files silently out of sync.
"""
from __future__ import annotations

import io
import json
import logging
import shutil
import tempfile
import zipfile
from datetime import date, datetime
from pathlib import Path, PurePosixPath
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
from .document_files import DEFAULT_DIR, safe_stored_name
from .document_files import MAX_BYTES as MAX_SCAN_BYTES

MANIFEST = "manifest.json"
SCANS_DIR = "scans/"
CHUNK_SIZE = 1024 * 1024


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
                name = safe_stored_name(record.stored_name)
                path = documents_dir / name if name is not None else None
                if name is None or not path.is_file():
                    missing.append(record.stored_name)  # reported in the manifest, never fatal
                    continue
                archive.write(path, SCANS_DIR + name)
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


def _open_archive(data: bytes) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(io.BytesIO(data))
    except (zipfile.BadZipFile, EOFError):
        raise BackupError("Это не ZIP-архив резервной копии Auto Insurer.") from None


def _validate_archive_names(archive: zipfile.ZipFile) -> None:
    for info in archive.infolist():
        name = info.filename
        if not name:
            continue
        if (
            "\\" in name
            or name.startswith("/")
            or any(part == ".." for part in PurePosixPath(name).parts)
        ):
            raise BackupError("Архив содержит недопустимый путь.")


def _read_payload(archive: zipfile.ZipFile) -> tuple[dict[str, Any], dict[str, Any]]:
    names = set(archive.namelist())
    if "backup.json" not in names:
        raise BackupError("В архиве нет файла backup.json — это не резервная копия Auto Insurer.")
    try:
        payload = json.loads(archive.read("backup.json").decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise BackupError("Файл backup.json внутри архива испорчен.") from None
    manifest: dict[str, Any] = {}
    if MANIFEST in names:
        try:
            manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            manifest = {}
    return payload, manifest


def read_archive(data: bytes) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return (backup payload, manifest) or raise BackupError with a Russian explanation."""
    with _open_archive(data) as archive:
        _validate_archive_names(archive)
        return _read_payload(archive)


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
        missing = manifest.get("scans_missing")
        if isinstance(missing, list) and missing:
            result["warnings"].append(
                "В копии не хватает файлов сканов: " + ", ".join(str(name) for name in missing)
            )
    return result


def _expected_scan_names(payload: dict[str, Any]) -> list[str]:
    rows = payload.get("tables", {}).get("client_document_files", [])
    names: list[str] = []
    for row in rows:
        name = row.get("stored_name") if isinstance(row, dict) else None
        if safe_stored_name(name) != name:
            raise BackupError("В копии есть запись скана с недопустимым именем файла.")
        names.append(name)
    return names


def _scan_entries(
    archive: zipfile.ZipFile, expected: set[str]
) -> dict[str, zipfile.ZipInfo]:
    entries: dict[str, zipfile.ZipInfo] = {}
    for info in archive.infolist():
        if info.is_dir() or not info.filename.startswith(SCANS_DIR):
            continue
        name = info.filename[len(SCANS_DIR):]
        if safe_stored_name(name) != name:
            raise BackupError("Архив содержит недопустимый путь к скану.")
        if name not in expected:
            continue
        if info.file_size > MAX_SCAN_BYTES:
            raise BackupError(f"Файл скана «{name}» больше 20 МБ.")
        if name in entries:
            raise BackupError("В архиве два файла скана с одним именем.")
        entries[name] = info
    return entries


def _extract_scans(
    archive: zipfile.ZipFile,
    entries: dict[str, zipfile.ZipInfo],
    staging_dir: Path,
) -> None:
    for name, info in entries.items():
        target = staging_dir / name
        total = 0
        try:
            with archive.open(info) as source, target.open("wb") as destination:
                while True:
                    chunk = source.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_SCAN_BYTES:
                        raise BackupError(f"Файл скана «{name}» больше 20 МБ.")
                    destination.write(chunk)
        except BackupError:
            raise
        except (OSError, RuntimeError, zipfile.BadZipFile) as error:
            logging.getLogger(__name__).exception("Could not unpack the scan %s", name)
            raise BackupError(f"Не удалось распаковать скан «{name}».") from error


def _rollback_scan_files(operations: list[tuple[Path, Path | None]]) -> list[str]:
    errors: list[str] = []
    for target, old_backup in reversed(operations):
        try:
            if target.exists():
                target.unlink()
            if old_backup is not None and old_backup.exists():
                old_backup.replace(target)
        except OSError as error:
            logging.getLogger(__name__).exception("Could not roll back the scan %s", target)
            errors.append(f"{target.name}: {error}")
    return errors


def _install_scan_files(
    staging_dir: Path,
    names: list[str],
    documents_dir: Path,
) -> tuple[Path, list[tuple[Path, Path | None]]]:
    documents_dir.mkdir(parents=True, exist_ok=True)
    backup_dir = Path(tempfile.mkdtemp(prefix=".restore-old-", dir=documents_dir.parent))
    operations: list[tuple[Path, Path | None]] = []
    try:
        for name in names:
            target = documents_dir / name
            old_backup = backup_dir / name
            had_old = target.exists()
            if had_old:
                target.replace(old_backup)
            operations.append((target, old_backup if had_old else None))
            (staging_dir / name).replace(target)
    except OSError as error:
        rollback_errors = _rollback_scan_files(operations)
        if rollback_errors:
            raise BackupError(
                "Не удалось заменить файлы сканов; старые файлы сохранены в "
                + str(backup_dir)
            ) from error
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise
    return backup_dir, operations


def restore_archive(
    session: Session,
    data: bytes,
    *,
    documents_dir: Path = DEFAULT_DIR,
    safety_dir: Path | None = DEFAULT_SAFETY_DIR,
) -> dict[str, Any]:
    """Restore the database from the archive and swap in the scans with rollback.

    The safety copy is written before any file or database change. Scans are extracted to a staging
    folder first, then installed while keeping old files aside; if the database restore fails, the file
    swap is rolled back. Missing scans are returned explicitly as ``scans_missing`` and ``partial``.
    """
    staging_dir: Path | None = None
    backup_dir: Path | None = None
    operations: list[tuple[Path, Path | None]] = []
    missing: list[str] = []
    restored_scans = 0
    try:
        with _open_archive(data) as archive:
            _validate_archive_names(archive)
            payload, manifest = _read_payload(archive)
            errors = validate_backup(payload)
            if errors:
                raise BackupError(" ".join(errors))
            scans_included = (manifest.get("scans") or payload.get("scans")) != "excluded"
            expected = _expected_scan_names(payload)
            entries: dict[str, zipfile.ZipInfo] = {}
            if scans_included:
                documents_dir.parent.mkdir(parents=True, exist_ok=True)
                staging_dir = Path(
                    tempfile.mkdtemp(prefix=".restore-scans-", dir=documents_dir.parent)
                )
                entries = _scan_entries(archive, set(expected))
                _extract_scans(archive, entries, staging_dir)
                missing = sorted(name for name in expected if name not in entries)

        safety_path: Path | None = None
        if safety_dir is not None:
            try:
                safety_path = _write_safety_copy(session, safety_dir)
            except OSError:
                logging.getLogger(__name__).exception("Could not write the safety copy")
                raise BackupError(
                    "Не удалось сохранить страховочную копию текущих данных, восстановление отменено."
                ) from None

        if scans_included:
            names = [name for name in expected if name in entries]
            if names:
                try:
                    backup_dir, operations = _install_scan_files(
                        staging_dir, names, documents_dir
                    )
                except OSError as error:
                    logging.getLogger(__name__).exception("Could not install the scans")
                    raise BackupError(
                        "Не удалось заменить файлы сканов; восстановление отменено."
                    ) from error
                restored_scans = len(names)

        result = restore_backup(session, payload, safety_dir=None)
    except Exception as error:
        if operations:
            rollback_errors = _rollback_scan_files(operations)
            if rollback_errors:
                raise BackupError(
                    "Не удалось восстановить данные; часть файлов сканов могла остаться изменённой. "
                    f"Старые файлы сохранены в {backup_dir}, страховочная копия базы — в data/backups."
                ) from error
            if backup_dir is not None:
                shutil.rmtree(backup_dir, ignore_errors=True)
        raise
    else:
        if backup_dir is not None:
            shutil.rmtree(backup_dir, ignore_errors=True)
        return {
            "restored": result["restored"],
            "safety_copy": str(safety_path) if safety_path else None,
            "scans_included": scans_included,
            "scans_restored": restored_scans,
            "scans_missing": missing,
            "partial": bool(missing),
        }
    finally:
        if staging_dir is not None:
            shutil.rmtree(staging_dir, ignore_errors=True)
