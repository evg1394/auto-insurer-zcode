from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import InsuranceRequest, RequestStatusHistory
from .activity import record_event
from .request_statuses import TERMINAL_STATUSES


def change_request_status(
    session: Session, request: InsuranceRequest, new_status: str, source: str
) -> bool:
    """Set a request status and log it. No-op (returns False) when the status is unchanged.

    The caller commits, so the status and its history row are saved atomically.
    """
    if request.status == new_status:
        return False
    previous_status = request.status
    session.add(
        RequestStatusHistory(
            request_id=request.id, from_status=request.status, to_status=new_status, source=source
        )
    )
    record_event(
        session, "request.status_changed",
        entity_type="request", entity_id=request.id,
        client_id=request.client_id, request_id=request.id,
        title=request.title,
        payload={"from": previous_status, "to": new_status, "source": source},
    )
    request.status = new_status
    closed_at = getattr(request, "closed_at", None)
    if new_status in TERMINAL_STATUSES:
        if closed_at is None:
            request.closed_at = datetime.now(UTC)
    else:
        request.closed_at = None
    from .automation import sync_request_task

    sync_request_task(session, request)
    return True


def list_status_history(session: Session, request_id: UUID) -> list[RequestStatusHistory]:
    return list(
        session.scalars(
            select(RequestStatusHistory)
            .where(RequestStatusHistory.request_id == request_id)
            .order_by(RequestStatusHistory.changed_at, RequestStatusHistory.id)
        )
    )
