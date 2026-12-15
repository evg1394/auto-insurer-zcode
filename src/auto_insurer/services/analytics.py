"""Portfolio analytics for the «Аналитика» page: totals, monthly premium, insurers, products, renewals."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import InsuranceRequest, IssuedPolicy, RefusalReason

ACTIVE_POLICY_STATUSES = ("issued", "active")
TERMINAL_REQUEST_STATUSES = {"issued", "refused", "cancelled", "won"}
MONTH_NAMES = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def money(value: Decimal | float | None) -> str:
    if value is None:
        return "0,00"
    return f"{Decimal(value):,.2f}".replace(",", " ").replace(".", ",")


def _shift_months(day: date, months: int) -> date:
    month_index = day.year * 12 + (day.month - 1) + months
    year, month = divmod(month_index, 12)
    return date(year, month + 1, 1)


def _month_label(value: date) -> str:
    return f"{MONTH_NAMES[value.month - 1]} {str(value.year)[2:]}"


def period_bounds(
    *, today: date | None = None, start: date | None = None, end: date | None = None,
    months: int = 12,
) -> tuple[date, date]:
    reference = end or today or date.today()
    period_start = start or _shift_months(date(reference.year, reference.month, 1), -(months - 1))
    period_start = min(period_start, reference)
    return period_start, reference


def analytics_overview(
    session: Session, *, today: date | None = None, months: int = 12,
    start: date | None = None, end: date | None = None,
) -> dict[str, object]:
    period_start, reference = period_bounds(
        today=today, start=start, end=end, months=months
    )
    span = (reference.year - period_start.year) * 12 + reference.month - period_start.month + 1

    active_policies = session.scalar(
        select(func.count())
        .select_from(IssuedPolicy)
        .where(
            IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES),
            IssuedPolicy.end_date >= reference,
        )
    ) or 0
    premium_total, premium_count = session.execute(
        select(func.coalesce(func.sum(IssuedPolicy.premium_amount), 0), func.count())
        .where(
            IssuedPolicy.issued_at >= period_start,
            IssuedPolicy.issued_at <= reference,
            IssuedPolicy.source == "crm",
        )
    ).one()
    average_premium = (Decimal(premium_total) / premium_count) if premium_count else Decimal(0)
    commission_total, commission_base = session.execute(
        select(
            func.coalesce(func.sum(IssuedPolicy.commission_amount), 0),
            func.coalesce(
                func.sum(
                    func.coalesce(IssuedPolicy.premium_amount, 0)
                ).filter(IssuedPolicy.commission_amount.is_not(None)),
                0,
            ),
        )
        .where(
            IssuedPolicy.issued_at >= period_start,
            IssuedPolicy.issued_at <= reference,
            IssuedPolicy.source == "crm",
        )
    ).one()
    commission_rate = (
        round(Decimal(commission_total) * 100 / Decimal(commission_base)) if commission_base else 0
    )

    open_requests = session.scalar(
        select(func.count())
        .select_from(InsuranceRequest)
        .where(InsuranceRequest.status.notin_(TERMINAL_REQUEST_STATUSES))
    ) or 0
    requests_total = session.scalar(select(func.count()).select_from(InsuranceRequest)) or 0
    requests_issued = session.scalar(
        select(func.count())
        .select_from(InsuranceRequest)
        .where(InsuranceRequest.status == "issued")
    ) or 0
    conversion = round(requests_issued * 100 / requests_total) if requests_total else 0

    policy_rows = session.execute(
        select(IssuedPolicy.issued_at, IssuedPolicy.premium_amount)
        .where(
            IssuedPolicy.issued_at >= period_start,
            IssuedPolicy.issued_at <= reference,
            IssuedPolicy.source == "crm",
        )
    ).all()
    by_month: dict[date, tuple[int, Decimal]] = {}
    for issued_at, premium in policy_rows:
        day = issued_at.date() if hasattr(issued_at, "date") else issued_at
        month_start = day.replace(day=1)
        policies, total = by_month.get(month_start, (0, Decimal(0)))
        by_month[month_start] = (policies + 1, total + (premium or Decimal(0)))
    monthly = []
    for index in range(span):
        month_start = _shift_months(period_start, index)
        policies, premium = by_month.get(month_start, (0, Decimal(0)))
        monthly.append({
            "label": _month_label(month_start),
            "policies": policies,
            "premium": money(premium),
            "premium_value": float(premium),
        })
    peak = max((item["premium_value"] for item in monthly), default=0) or 1
    for item in monthly:
        item["height"] = round(item["premium_value"] * 100 / peak)

    def grouped(column) -> list[dict[str, object]]:
        rows = session.execute(
            select(
                column,
                func.count(),
                func.coalesce(func.sum(IssuedPolicy.premium_amount), 0),
                func.coalesce(func.sum(IssuedPolicy.commission_amount), 0),
            )
            .where(
                IssuedPolicy.issued_at >= period_start,
                IssuedPolicy.issued_at <= reference,
                IssuedPolicy.source == "crm",
            )
            .group_by(column)
            .order_by(func.sum(IssuedPolicy.premium_amount).desc())
        ).all()
        total = sum(Decimal(row[2] or 0) for row in rows) or Decimal(1)
        return [
            {
                "name": row[0] or "Не указано",
                "policies": row[1],
                "premium": money(row[2]),
                "commission": money(row[3]),
                "share": round(float(Decimal(row[2] or 0) * 100 / total)),
            }
            for row in rows
        ]

    renewals = {
        "30": session.scalar(
            select(func.count())
            .select_from(IssuedPolicy)
            .where(
                IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES),
                IssuedPolicy.end_date >= reference,
                IssuedPolicy.end_date <= reference + timedelta(days=30),
            )
        ) or 0,
    }
    for days in (60, 90):
        renewals[str(days)] = session.scalar(
            select(func.count())
            .select_from(IssuedPolicy)
            .where(
                IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES),
                IssuedPolicy.end_date >= reference,
                IssuedPolicy.end_date <= reference + timedelta(days=days),
            )
        ) or 0

    refusal_rows = session.execute(
        select(RefusalReason.label, func.count())
        .join(InsuranceRequest, InsuranceRequest.refusal_reason_id == RefusalReason.id)
        .where(
            InsuranceRequest.status.in_(("refused", "cancelled")),
            InsuranceRequest.updated_at >= period_start,
        )
        .group_by(RefusalReason.label)
        .order_by(func.count().desc())
    ).all()
    refused_total = session.scalar(
        select(func.count())
        .select_from(InsuranceRequest)
        .where(
            InsuranceRequest.status.in_(("refused", "cancelled")),
            InsuranceRequest.updated_at >= period_start,
        )
    ) or 0
    labeled = sum(int(row[1]) for row in refusal_rows)
    refusals = {
        "rows": [
            {
                "label": row[0],
                "count": int(row[1]),
                "share": round(int(row[1]) * 100 / refused_total) if refused_total else 0,
            }
            for row in refusal_rows
        ],
        "total": refused_total,
        "without_reason": max(refused_total - labeled, 0),
    }

    return {
        "totals": {
            "active_policies": active_policies,
            "premium_12m": money(premium_total),
            "average_premium": money(average_premium),
            "commission_12m": money(commission_total),
            "commission_rate": commission_rate,
            "open_requests": open_requests,
            "conversion": conversion,
        },
        "monthly": monthly,
        "insurers": grouped(IssuedPolicy.insurer_name),
        "products": grouped(IssuedPolicy.product_name),
        "renewals": renewals,
        "refusals": refusals,
        "period": f"{_month_label(period_start)} — {_month_label(reference)}",
        "period_start": period_start.isoformat(),
        "period_end": reference.isoformat(),
    }
