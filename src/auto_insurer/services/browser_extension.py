"""Server side of the browser assistant (СекретарЪ-like): pairing code, request list, job, results.

The extension fills forms in the agent's own, already logged-in insurer accounts and sends the
prices back. It talks only to the local CRM and proves itself with a pairing code (X-Extension-Token).
"""
from __future__ import annotations

import hmac
from secrets import token_urlsafe
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest, RequestDataSnapshot
from ..schemas import CalculationAttemptCreate, ExtensionResultsIn
from .calculation_runner import _mark_failed as mark_attempt_failed
from .calculations import create_calculation_attempt, create_quote
from .integrations import resolve_credentials, update_integration
from .requests import create_request_snapshot

PROVIDER = "browser_extension"
OPEN_STATUSES = (
    "new", "data_collection", "calculation", "offer_sent", "awaiting_decision", "issuance",
)


def generate_pairing_token(session: Session) -> str:
    """Create (and store encrypted) a new pairing code; the old one stops working. Shown once."""
    token = token_urlsafe(32)
    update_integration(session, PROVIDER, enabled=True, secret=token)
    return token


def verify_token(session: Session, token: str | None) -> bool:
    credentials = resolve_credentials(session, PROVIDER)
    if not token or not credentials.available or not credentials.secret:
        return False
    return hmac.compare_digest(credentials.secret.encode(), token.encode())


def list_open_requests(session: Session, limit: int = 30) -> list[dict[str, Any]]:
    rows = session.execute(
        select(InsuranceRequest, Client)
        .join(Client, Client.id == InsuranceRequest.client_id)
        .where(InsuranceRequest.status.in_(OPEN_STATUSES))
        .order_by(InsuranceRequest.updated_at.desc())
        .limit(min(max(limit, 1), 100))
    ).all()
    result = []
    for request, client in rows:
        name = " ".join(p for p in (client.last_name, client.first_name, client.middle_name) if p)
        result.append(
            {
                "id": str(request.id),
                "title": request.title,
                "client_name": name or client.organization_name or "Без имени",
                "insurance_type": request.insurance_type,
                "status": request.status,
            }
        )
    return result


def get_job(session: Session, request_id: UUID) -> dict[str, Any] | None:
    """Latest saved data of the request (a snapshot is created if none exists yet)."""
    if session.get(InsuranceRequest, request_id) is None:
        return None
    snapshot = session.scalar(
        select(RequestDataSnapshot)
        .where(RequestDataSnapshot.request_id == request_id)
        .order_by(RequestDataSnapshot.version.desc())
        .limit(1)
    )
    if snapshot is None:
        created = create_request_snapshot(session, request_id)
        if created is None:
            return None
        return {"request_id": str(request_id), "snapshot_id": str(created.id),
                "version": created.version, "data": created.data_json}
    return {"request_id": str(request_id), "snapshot_id": str(snapshot.id),
            "version": snapshot.version, "data": snapshot.data_json}


def submit_results(
    session: Session, request_id: UUID, payload: ExtensionResultsIn
) -> dict[str, Any] | None:
    """Store what the extension collected as an attempt with offers, or as a failed attempt."""
    attempt = create_calculation_attempt(
        session,
        request_id,
        CalculationAttemptCreate(provider_code=payload.provider_code, provider_type=payload.provider_type),
    )
    if attempt is None:
        return None
    if payload.error or not payload.offers:
        mark_attempt_failed(
            session, attempt.id, "extension",
            payload.error or "Расширение не нашло предложений на странице.",
        )
        return {"attempt_id": str(attempt.id), "status": "failed", "quotes": 0}
    for offer in payload.offers:
        create_quote(session, request_id, attempt.id, offer)
    return {"attempt_id": str(attempt.id), "status": "completed", "quotes": len(payload.offers)}
