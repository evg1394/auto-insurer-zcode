"""Offers of one request as a CSV file that Excel opens correctly (UTF-8 BOM, «;» delimiter)."""
from __future__ import annotations

import csv
import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import InsuranceQuote, InsuranceRequest

HEADER = ["Страховая", "Продукт", "Премия, ₽", "Действует до", "Статус"]
STATUS_LABELS = {"offered": "Предложено", "selected": "Выбрано", "rejected": "Отклонено", "expired": "Истекло"}


def _safe(value: str) -> str:
    # Spreadsheet formula injection: a cell that starts with = + - @ would be executed by Excel.
    return "'" + value if value[:1] in ("=", "+", "-", "@") else value


def build_offers_csv(offers: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for offer in offers:
        premium = offer["premium_amount"]
        valid = offer.get("valid_until")
        writer.writerow([
            _safe(str(offer.get("insurer_name") or "")),
            _safe(str(offer.get("product_name") or "")),
            f"{Decimal(premium):.2f}".replace(".", ","),
            valid.strftime("%d.%m.%Y") if isinstance(valid, (date, datetime)) else "",
            STATUS_LABELS.get(offer.get("status"), str(offer.get("status") or "")),
        ])
    return "﻿" + out.getvalue()


def get_request_offers_csv(session: Session, request_id: UUID) -> str | None:
    if session.get(InsuranceRequest, request_id) is None:
        return None
    quotes = session.scalars(
        select(InsuranceQuote)
        .where(InsuranceQuote.request_id == request_id)
        .order_by(InsuranceQuote.premium_amount.asc())
    ).all()
    return build_offers_csv([
        {"insurer_name": q.insurer_name, "product_name": q.product_name,
         "premium_amount": q.premium_amount, "valid_until": q.valid_until, "status": q.status}
        for q in quotes
    ])
