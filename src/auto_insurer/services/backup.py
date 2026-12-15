"""One-file backup of every CRM table, and restoring it.

The payload is plain JSON: the owner can keep the file anywhere and read it without the app.

Values are stored as JSON-friendly text: dates as ISO strings, money as strings (no float rounding), UUIDs as
strings. Rows keep their table names, so a restore can load them table by table in dependency order.

Restoring replaces the whole dataset, so it always writes a safety copy of the current data first and runs in
one transaction: a failure leaves the database untouched.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import delete, func, insert, select, types
from sqlalchemy.orm import Session

from ..db import Base
from ..paths import data_path

FORMAT = "auto-insurer-backup"
VERSION = 1
DEFAULT_SAFETY_DIR = data_path("backups")


class BackupError(ValueError):
    """The file cannot be restored as a backup."""


def _jsonable(value: Any) -> Any:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, UUID):
        return str(value)
    return value


def build_backup(session: Session, *, created_at: datetime | None = None) -> dict[str, Any]:
    tables: dict[str, list[dict[str, Any]]] = {}
    for mapper in Base.registry.mappers:
        model = mapper.class_
        names = [column.key for column in mapper.columns]
        tables[model.__tablename__] = [
            {name: _jsonable(getattr(row, name)) for name in names}
            for row in session.scalars(select(model)).all()
        ]
    return {
        "format": FORMAT,
        "version": VERSION,
        "created_at": (created_at or datetime.now(UTC)).isoformat(),
        "tables": tables,
    }


def backup_bytes(session: Session) -> bytes:
    return json.dumps(build_backup(session), ensure_ascii=False, indent=1).encode("utf-8")


def backup_file_name(today: date | None = None) -> str:
    return f"backup-{(today or date.today()):%Y-%m-%d}.json"


def _convert_value(column: Any, value: Any) -> Any:
    if value is None or value == "":
        return None
    column_type = column.type
    if isinstance(column_type, (types.UUID, types.Uuid)):
        return UUID(str(value))
    if isinstance(column_type, types.DateTime):
        return datetime.fromisoformat(str(value))
    if isinstance(column_type, types.Date):
        return date.fromisoformat(str(value)[:10])
    if isinstance(column_type, types.Numeric):
        return Decimal(str(value))
    if isinstance(column_type, types.JSON) and isinstance(value, str):
        return json.loads(value)
    return value


def validate_backup(payload: Any) -> list[str]:
    """Everything that would make a restore fail, in plain Russian."""
    if not isinstance(payload, dict):
        return ["Файл не похож на резервную копию Auto Insurer."]
    errors: list[str] = []
    if payload.get("format") != FORMAT:
        errors.append("Это не резервная копия Auto Insurer.")
    if payload.get("version") != VERSION:
        errors.append(f"Неподдерживаемая версия копии: {payload.get('version')!r}.")
    tables = payload.get("tables")
    if not isinstance(tables, dict):
        return errors + ["В файле нет раздела с таблицами."]
    known = {table.name: table for table in Base.metadata.sorted_tables}
    unknown = sorted(set(tables) - set(known))
    if unknown:
        errors.append("В файле есть неизвестные таблицы: " + ", ".join(unknown) + ".")
    for name, rows in tables.items():
        table = known.get(name)
        if table is None:
            continue
        if not isinstance(rows, list):
            errors.append(f"Таблица «{name}» в файле испорчена.")
            continue
        columns = {column.name for column in table.columns}
        for row in rows:
            if not isinstance(row, dict):
                errors.append(f"Таблица «{name}» в файле испорчена.")
                break
            extra = sorted(set(row) - columns)
            if extra:
                errors.append(f"Таблица «{name}»: неизвестные поля " + ", ".join(extra) + ".")
                break
    return errors


def preview_backup(session: Session, payload: Any) -> dict[str, Any]:
    """What the file contains and what it would replace; never changes anything."""
    errors = validate_backup(payload)
    if errors:
        return {"ok": False, "errors": errors}
    tables = payload["tables"]
    current = {
        table.name: session.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }
    incoming = {name: len(rows) for name, rows in tables.items()}
    missing = [table.name for table in Base.metadata.sorted_tables if table.name not in tables]
    warnings: list[str] = []
    if any(current.values()):
        warnings.append("Текущие данные будут полностью заменены содержимым файла.")
    if missing:
        warnings.append(
            "В файле нет таблиц: " + ", ".join(missing) + " — после восстановления они станут пустыми."
        )
    return {
        "ok": True,
        "created_at": payload.get("created_at"),
        "incoming": incoming,
        "current": current,
        "warnings": warnings,
        "total_rows": sum(incoming.values()),
    }


def _write_safety_copy(session: Session, directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    path = directory / f"backup-before-restore-{stamp}.json"
    path.write_text(json.dumps(build_backup(session), ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def restore_backup(
    session: Session, payload: Any, *, safety_dir: Path | None = DEFAULT_SAFETY_DIR
) -> dict[str, Any]:
    """Replace every CRM table with the file contents; one transaction, safety copy first."""
    errors = validate_backup(payload)
    if errors:
        raise BackupError(" ".join(errors))
    safety_path: Path | None = None
    if safety_dir is not None:
        try:
            safety_path = _write_safety_copy(session, safety_dir)
        except OSError:
            logging.getLogger(__name__).exception("Could not write the safety copy")
            raise BackupError(
                "Не удалось сохранить страховочную копию текущих данных, восстановление отменено."
            ) from None
    tables = payload["tables"]
    try:
        for table in reversed(Base.metadata.sorted_tables):
            session.execute(delete(table))
        for table in Base.metadata.sorted_tables:
            rows = tables.get(table.name, [])
            if not rows:
                continue
            session.execute(
                insert(table),
                [
                    {
                        column.name: _convert_value(column, row.get(column.name))
                        for column in table.columns
                    }
                    for row in rows
                ],
            )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return {
        "restored": {
            table.name: len(tables.get(table.name, []))
            for table in Base.metadata.sorted_tables
        },
        "safety_copy": str(safety_path) if safety_path else None,
    }
