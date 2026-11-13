"""Ready-made text for the client with the current offers. Local, no AI, nothing is sent anywhere."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceQuote, InsuranceRequest

ACTIVE_QUOTE_STATUSES = ("offered", "selected")


def _money(value: Decimal | float) -> str:
    return f"{Decimal(value):,.2f}".replace(",", " ").replace(".00", "") + " ₽"


def _date(value: date | datetime | None) -> str:
    return value.strftime("%d.%m.%Y") if value else ""


def build_client_message(
    *,
    first_name: str | None,
    middle_name: str | None,
    request_title: str,
    start_date: date | None,
    end_date: date | None,
    offers: list[dict[str, Any]],
) -> str:
    """offers: dicts with insurer_name, product_name, premium_amount, valid_until (cheapest first)."""
    name = " ".join(part for part in (first_name, middle_name) if part)
    lines = [f"Здравствуйте, {name}!" if name else "Здравствуйте!", ""]
    lines.append(f"По вашей заявке «{request_title}» подготовил варианты:")
    for number, offer in enumerate(offers, start=1):
        line = f"{number}. {offer['insurer_name']} — {_money(offer['premium_amount'])}"
        if offer.get("product_name"):
            line += f" ({offer['product_name']})"
        if offer.get("valid_until"):
            line += f", действует до {_date(offer['valid_until'])}"
        lines.append(line)
    if start_date or end_date:
        period = " ".join(
            part for part in (f"с {_date(start_date)}" if start_date else "", f"по {_date(end_date)}" if end_date else "") if part
        )
        lines += ["", f"Период страхования: {period}."]
    lines += ["", "Какой вариант вам подходит? Если нужно, подберу другие условия."]
    return "\n".join(lines)


def get_request_client_message(session: Session, request_id: UUID) -> dict[str, Any] | None:
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        return None
    client = session.get(Client, request.client_id)
    quotes = session.scalars(
        select(InsuranceQuote)
        .where(InsuranceQuote.request_id == request_id, InsuranceQuote.status.in_(ACTIVE_QUOTE_STATUSES))
        .order_by(InsuranceQuote.premium_amount.asc())
    ).all()
    if not quotes:
        return {"offers": 0, "text": ""}
    text = build_client_message(
        first_name=client.first_name if client else None,
        middle_name=client.middle_name if client else None,
        request_title=request.title,
        start_date=request.start_date,
        end_date=request.end_date,
        offers=[
            {
                "insurer_name": q.insurer_name,
                "product_name": q.product_name,
                "premium_amount": q.premium_amount,
                "valid_until": q.valid_until,
            }
            for q in quotes
        ],
    )
    return {"offers": len(quotes), "text": text}
