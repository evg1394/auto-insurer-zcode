"""One-file backup of every CRM table.

The payload is plain JSON: the owner can keep the file anywhere and read it without the app. Restoring is a
separate, deliberately careful step — this module only writes the backup.

Values are stored as JSON-friendly text: dates as ISO strings, money as strings (no float rounding), UUIDs as
strings. Rows keep their table names, so a future restore can load them table by table in dependency order.
"""
from __future__ import annotations

import json
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Base

FORMAT = "auto-insurer-backup"
VERSION = 1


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
