"""Run a calculation through a connector and store the outcome as an attempt with offers.

Rules: a connector failure never raises to the caller and never blocks manual entry (the attempt is
saved as `failed` with a readable message); the same saved snapshot is not sent to the same provider
twice within 15 minutes (avoids duplicate paid calls) — the earlier result is returned instead.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import CalculationAttempt, InsuranceRequest, RequestDataSnapshot
from ..schemas import CalculationAttemptCreate, CalculationAttemptRead, InsuranceQuoteRead
from .calculations import create_calculation_attempt, create_quote
from .connectors import ConnectorError, get_connector
from .integrations import resolve_credentials

logger = logging.getLogger(__name__)
REUSE_WINDOW = timedelta(minutes=15)


class ConnectorNotFound(LookupError):
    pass


class ConnectorUnavailable(RuntimeError):
    pass


def _latest_snapshot_id(session: Session, request_id: UUID) -> UUID | None:
    return session.scalar(
        select(RequestDataSnapshot.id)
        .where(RequestDataSnapshot.request_id == request_id)
        .order_by(RequestDataSnapshot.version.desc())
        .limit(1)
    )


def _recent_completed_attempt(
    session: Session, request_id: UUID, provider_code: str, snapshot_id: UUID, since: datetime
) -> CalculationAttempt | None:
    return session.scalar(
        select(CalculationAttempt)
        .where(
            CalculationAttempt.request_id == request_id,
            CalculationAttempt.provider_code == provider_code,
            CalculationAttempt.snapshot_id == snapshot_id,
            CalculationAttempt.status == "completed",
            CalculationAttempt.finished_at >= since,
        )
        .order_by(CalculationAttempt.sequence.desc())
        .limit(1)
    )


def _attempt_quotes(session: Session, attempt_id: UUID) -> list[InsuranceQuoteRead]:
    from ..models import InsuranceQuote

    rows = session.scalars(
        select(InsuranceQuote).where(InsuranceQuote.calculation_attempt_id == attempt_id)
    ).all()
    return [InsuranceQuoteRead.model_validate(row) for row in rows]


def _mark_failed(session: Session, attempt_id: UUID, code: str, message: str) -> None:
    attempt = session.get(CalculationAttempt, attempt_id)
    attempt.status = "failed"
    attempt.error_code = code[:100]
    attempt.error_message = message
    attempt.finished_at = datetime.now(UTC)
    session.commit()


def run_connector_calculation(
    session: Session, request_id: UUID, provider_code: str, now: datetime | None = None
) -> dict[str, Any] | None:
    """Returns {attempt, quotes, reused}; None if the request does not exist.

    Raises ConnectorNotFound / ConnectorUnavailable (switched off) / ValueError (no saved snapshot).
    """
    connector = get_connector(provider_code)
    if connector is None:
        raise ConnectorNotFound(provider_code)
    if session.get(InsuranceRequest, request_id) is None:
        return None
    credentials = resolve_credentials(session, provider_code)
    if not credentials.available:
        raise ConnectorUnavailable("Подключение выключено или не настроено в разделе «Интеграции».")

    snapshot_id = _latest_snapshot_id(session, request_id)
    if snapshot_id is not None:
        since = (now or datetime.now(UTC)) - REUSE_WINDOW
        recent = _recent_completed_attempt(session, request_id, provider_code, snapshot_id, since)
        if recent is not None:
            return {
                "attempt": CalculationAttemptRead.model_validate(recent),
                "quotes": _attempt_quotes(session, recent.id),
                "reused": True,
            }

    attempt = create_calculation_attempt(
        session,
        request_id,
        CalculationAttemptCreate(provider_code=provider_code, provider_type=connector.info.provider_type),
    )
    if attempt is None:
        return None
    try:
        offers = connector.calculate(attempt.request_snapshot_json, credentials)
        if not offers:
            raise ConnectorError("no_offers", "Подключение не вернуло предложений.")
    except ConnectorError as error:
        _mark_failed(session, attempt.id, error.code, error.message)
    except Exception as error:  # noqa: BLE001 - a connector bug must not break the form
        logger.warning("Connector %s failed: %s", provider_code, type(error).__name__)
        _mark_failed(
            session, attempt.id, "internal", "Не удалось получить расчёт. Внесите предложения вручную."
        )
    else:
        for offer in offers:
            create_quote(session, request_id, attempt.id, offer)
    stored = session.get(CalculationAttempt, attempt.id)
    return {
        "attempt": CalculationAttemptRead.model_validate(stored),
        "quotes": _attempt_quotes(session, attempt.id),
        "reused": False,
    }
