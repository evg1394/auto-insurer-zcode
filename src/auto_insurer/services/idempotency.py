"""Idempotency keys for write API requests.

n8n may retry a request after a timeout. With `Idempotency-Key: <value>` the CRM returns the first stored answer
instead of creating a second client/request/task. Keys are kept for a week.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import IdempotencyKey

KEY_PATTERN = re.compile(r"^[A-Za-z0-9_.:-]{8,120}$")
RETENTION_DAYS = 7


class KeyReuse(ValueError):
    """The same key was already used for a different method/path."""


@dataclass(frozen=True)
class StoredResponse:
    status_code: int
    body: bytes
    content_type: str


def normalize_key(value: str | None) -> str | None:
    key = (value or "").strip()
    return key if KEY_PATTERN.fullmatch(key) else None


def find(session: Session, key: str, *, method: str, path: str) -> StoredResponse | None:
    row = session.get(IdempotencyKey, key)
    if row is None:
        return None
    if row.method != method or row.path != path:
        raise KeyReuse("Этот Idempotency-Key уже использован для другого запроса.")
    return StoredResponse(row.status_code, row.response_body.encode("utf-8"), row.content_type)


def cleanup(session: Session, *, days: int = RETENTION_DAYS) -> int:
    cutoff = datetime.now(UTC) - timedelta(days=days)
    result = session.execute(delete(IdempotencyKey).where(IdempotencyKey.created_at < cutoff))
    session.commit()
    return int(result.rowcount or 0)


def remember(
    session: Session,
    key: str,
    *,
    method: str,
    path: str,
    status_code: int,
    body: bytes,
    content_type: str,
) -> StoredResponse:
    cleanup(session)
    session.add(
        IdempotencyKey(
            key=key,
            method=method,
            path=path,
            status_code=status_code,
            content_type=content_type[:120],
            response_body=body.decode("utf-8", "replace"),
        )
    )
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        stored = find(session, key, method=method, path=path)
        if stored is not None:
            return stored
        raise
    return StoredResponse(status_code, body, content_type)
