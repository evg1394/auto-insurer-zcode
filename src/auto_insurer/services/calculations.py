from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CalculationAttempt, InsuranceQuote, InsuranceRequest, RequestDataSnapshot
from ..schemas import (
    CalculationAttemptCreate,
    CalculationAttemptRead,
    InsuranceQuoteCreate,
    InsuranceQuoteRead,
    InsuranceQuoteStatusUpdate,
)
from .automation import safe_ensure_follow_up_task
from .status_history import change_request_status

REQUEST_CALCULATION_START_STATUSES = {"draft", "awaiting_documents", "underwriting"}
REQUEST_OFFER_READY_STATUSES = {"draft", "awaiting_documents", "underwriting", "calculating"}


def _advance_request_status(
    session: Session,
    request: InsuranceRequest,
    allowed_current: set[str],
    next_status: str,
    source: str = "calculation",
) -> None:
    """Advance workflow status only from expected earlier stages; never regress later stages."""
    if request.status in allowed_current:
        change_request_status(session, request, next_status, source)


def list_calculation_attempts(
    session: Session, request_id: UUID
) -> list[CalculationAttemptRead] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    attempts = session.scalars(
        select(CalculationAttempt)
        .where(CalculationAttempt.request_id == request_id)
        .order_by(CalculationAttempt.sequence.desc())
    ).all()
    return [CalculationAttemptRead.model_validate(item) for item in attempts]


def create_calculation_attempt(
    session: Session, request_id: UUID, data: CalculationAttemptCreate
) -> CalculationAttemptRead | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    latest_snapshot = session.scalar(
        select(RequestDataSnapshot)
        .where(RequestDataSnapshot.request_id == request_id)
        .order_by(RequestDataSnapshot.version.desc())
        .limit(1)
    )
    if latest_snapshot is None:
        raise ValueError("\u0421\u043d\u0430\u0447\u0430\u043b\u0430 \u0441\u043e\u0445\u0440\u0430\u043d\u0438\u0442\u0435 \u0437\u0430\u044f\u0432\u043a\u0443, \u0447\u0442\u043e\u0431\u044b \u0441\u043e\u0437\u0434\u0430\u0442\u044c \u0441\u043d\u0438\u043c\u043e\u043a \u0434\u0430\u043d\u043d\u044b\u0445 \u0434\u043b\u044f \u0440\u0430\u0441\u0447\u0451\u0442\u0430.")
    sequence = session.scalar(
        select(func.max(CalculationAttempt.sequence)).where(
            CalculationAttempt.request_id == request_id
        )
    ) or 0
    _advance_request_status(session, request, REQUEST_CALCULATION_START_STATUSES, "calculating")
    request.needs_fresh_calculation = False
    attempt = CalculationAttempt(
        id=uuid4(),
        request_id=request_id,
        snapshot_id=latest_snapshot.id,
        sequence=sequence + 1,
        provider_code=data.provider_code,
        provider_type=data.provider_type,
        status="pending",
        request_snapshot_json=dict(latest_snapshot.data_json),
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return CalculationAttemptRead.model_validate(attempt)


def list_request_quotes(session: Session, request_id: UUID) -> list[InsuranceQuoteRead] | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    quotes = session.scalars(
        select(InsuranceQuote)
        .where(InsuranceQuote.request_id == request_id)
        .order_by(InsuranceQuote.created_at.desc())
    ).all()
    return [InsuranceQuoteRead.model_validate(item) for item in quotes]


def create_quote(
    session: Session,
    request_id: UUID,
    attempt_id: UUID,
    data: InsuranceQuoteCreate,
) -> InsuranceQuoteRead | None:
    attempt = session.scalar(
        select(CalculationAttempt).where(
            CalculationAttempt.id == attempt_id,
            CalculationAttempt.request_id == request_id,
        )
    )
    if attempt is None:
        return None
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    _advance_request_status(session, request, REQUEST_OFFER_READY_STATUSES, "calculating")
    quote = InsuranceQuote(
        id=uuid4(),
        request_id=request_id,
        calculation_attempt_id=attempt_id,
        insurer_code=data.insurer_code,
        insurer_name=data.insurer_name,
        product_name=data.product_name,
        external_quote_id=data.external_quote_id,
        premium_amount=data.premium_amount,
        currency=data.currency,
        status="offered",
        valid_until=data.valid_until,
        details_json=data.details_json,
    )
    attempt.status = "completed"
    attempt.finished_at = datetime.now(UTC)
    session.add(quote)
    session.commit()
    session.refresh(quote)
    return InsuranceQuoteRead.model_validate(quote)


def update_quote_status(
    session: Session,
    request_id: UUID,
    quote_id: UUID,
    data: InsuranceQuoteStatusUpdate,
) -> InsuranceQuoteRead | None:
    quote = session.scalar(
        select(InsuranceQuote).where(
            InsuranceQuote.id == quote_id, InsuranceQuote.request_id == request_id
        )
    )
    if quote is None:
        return None
    if data.status == "selected":
        session.query(InsuranceQuote).filter(
            InsuranceQuote.request_id == request_id,
            InsuranceQuote.status == "selected",
            InsuranceQuote.id != quote_id,
        ).update(
            {InsuranceQuote.status: "offered", InsuranceQuote.refusal_reason: None},
            synchronize_session=False,
        )
        # Keep competing quotes in history instead of leaving many live offers visible.
        session.query(InsuranceQuote).filter(
            InsuranceQuote.request_id == request_id,
            InsuranceQuote.status == "offered",
            InsuranceQuote.id != quote_id,
        ).update(
            {
                InsuranceQuote.status: "rejected",
                InsuranceQuote.refusal_reason: "\u0414\u0440\u0443\u0433\u043e\u0435 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0435 \u0432\u044b\u0431\u0440\u0430\u043d\u043e",
            },
            synchronize_session=False,
        )
        quote.refusal_reason = None
    elif data.status == "offered":
        # Undo a selection and restore only offers automatically archived by that selection.
        if quote.status == "selected":
            session.query(InsuranceQuote).filter(
                InsuranceQuote.request_id == request_id,
                InsuranceQuote.status == "rejected",
                InsuranceQuote.refusal_reason
                == "\u0414\u0440\u0443\u0433\u043e\u0435 \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0435 \u0432\u044b\u0431\u0440\u0430\u043d\u043e",
            ).update(
                {InsuranceQuote.status: "offered", InsuranceQuote.refusal_reason: None},
                synchronize_session=False,
            )
        quote.refusal_reason = None
    elif data.status == "rejected":
        quote.refusal_reason = data.refusal_reason
    elif data.status == "expired":
        quote.refusal_reason = None
    quote.status = data.status
    session.commit()
    session.refresh(quote)
    return InsuranceQuoteRead.model_validate(quote)

REQUEST_AWAITING_PAYMENT_FROM = {"draft", "calculating", "awaiting_documents", "underwriting", "awaiting_payment"}


class QuoteStateError(ValueError):
    """The requested quote operation is not allowed in the quote's current state."""


def mark_quote_sent(
    session: Session, request_id: UUID, quote_id: UUID, sent: bool
) -> InsuranceQuoteRead | None:
    """Record (or undo) that the offer was handed to the client.

    Recording moves the request to `awaiting_payment` from earlier stages; selecting a quote
    never does. Undoing only clears the fact and does not roll the request status back.
    """
    quote = session.scalar(
        select(InsuranceQuote).where(
            InsuranceQuote.id == quote_id, InsuranceQuote.request_id == request_id
        )
    )
    if quote is None:
        return None
    if sent:
        if quote.status not in {"offered", "selected"}:
            raise QuoteStateError("Нельзя передать клиенту отклонённое или просроченное предложение.")
        newly_sent = quote.sent_to_client_at is None
        if newly_sent:
            quote.sent_to_client_at = datetime.now(UTC)
        request = session.get(InsuranceRequest, request_id)
        if request is not None:
            if newly_sent:
                safe_ensure_follow_up_task(session, request)
            _advance_request_status(
                session, request, REQUEST_AWAITING_PAYMENT_FROM, "awaiting_payment", "quote_sent"
            )
    else:
        quote.sent_to_client_at = None
    session.commit()
    session.refresh(quote)
    return InsuranceQuoteRead.model_validate(quote)
