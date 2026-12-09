"""Imported deals (requests with source «other») for analytics and client cards."""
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


def list_deals(
    session: Session,
    *,
    client_id=None,
    start: date | None = None,
    end: date | None = None,
) -> list[InsuranceRequest]:
    statement = select(InsuranceRequest).where(InsuranceRequest.source == "other")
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
    amounts = [amount for row in rows if (amount := parse_deal_amount(row.comment)) is not None]
    total = sum(amounts, Decimal(0))
    ever_count = session.scalar(
        select(func.count()).select_from(InsuranceRequest).where(InsuranceRequest.source == "other")
    ) or 0
    return {
        "count": len(rows),
        "ever_count": ever_count,
        "priced": len(amounts),
        "premium": money(total),
        "average": money(total / len(amounts)) if amounts else money(None),
    }
