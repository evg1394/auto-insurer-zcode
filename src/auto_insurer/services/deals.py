"""Imported deals (requests with source «deal») for analytics and client cards."""
from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import InsuranceRequest
from .analytics import money

_AMOUNT = re.compile(r"Стоимость:\s*([\d\s.,]+)")


def parse_deal_amount(comment: str | None) -> Decimal | None:
    match = _AMOUNT.search(comment or "")
    if not match:
        return None
    raw = match.group(1).replace(" ", "").replace(",", ".")
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def request_deal_amount(request) -> Decimal | None:
    """The amount of an imported deal: the dedicated field, falling back to the legacy comment."""
    amount = getattr(request, "deal_amount", None)
    if amount is not None:
        return amount
    return parse_deal_amount(getattr(request, "comment", None))


def list_deals(
    session: Session,
    *,
    client_id=None,
    start: date | None = None,
    end: date | None = None,
) -> list[InsuranceRequest]:
    statement = select(InsuranceRequest).where(InsuranceRequest.source == "deal")
    if client_id is not None:
        statement = statement.where(InsuranceRequest.client_id == client_id)
    if start is not None:
        statement = statement.where(InsuranceRequest.start_date >= start)
    if end is not None:
        statement = statement.where(InsuranceRequest.start_date <= end)
    return list(
        session.scalars(
            statement.order_by(InsuranceRequest.start_date.desc(), InsuranceRequest.created_at.desc())
        ).all()
    )


def deals_summary(
    session: Session, *, start: date | None = None, end: date | None = None
) -> dict[str, object]:
    rows = list_deals(session, start=start, end=end)
    amounts = [amount for row in rows if (amount := request_deal_amount(row)) is not None]
    total = sum(amounts, Decimal(0))
    ever_count = session.scalar(
        select(func.count()).select_from(InsuranceRequest).where(InsuranceRequest.source == "deal")
    ) or 0
    return {
        "count": len(rows),
        "ever_count": ever_count,
        "priced": len(amounts),
        "premium": money(total),
        "average": money(total / len(amounts)) if amounts else money(None),
    }
