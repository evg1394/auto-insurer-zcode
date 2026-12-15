"""Sales indicators for the dashboard, built only from real stored data."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceQuote, InsuranceRequest, IssuedPolicy

ACTIVE_STAGES = (
    ("draft", "Новые"),
    ("awaiting_documents", "Документы"),
    ("calculating", "Расчёт"),
    ("quote_sent", "КП отправлено"),
    ("underwriting", "Андеррайтинг"),
    ("awaiting_payment", "Оформление"),
)
EXPIRING_WITHIN_DAYS = 30
LIST_LIMIT = 5


def _product_key(value: str | None) -> str:
    return (value or "").strip().lower()


def is_renewed(policy: dict[str, Any], others: list[dict[str, Any]]) -> bool:
    """True when the same client already has a later policy for the same car and product.

    Matching is deliberately conservative: a different car never hides an expiring policy, a
    different product on the same car never hides it either (ОСАГО and КАСКО renew independently),
    and a policy without a car is only matched by an identical product name.
    """
    for other in others:
        if other["id"] == policy["id"] or other["client_id"] != policy["client_id"]:
            continue
        if other["end_date"] <= policy["end_date"]:
            continue
        if policy.get("vehicle_id") and other.get("vehicle_id"):
            if policy["vehicle_id"] != other["vehicle_id"]:
                continue
            policy_product = _product_key(policy.get("product_name"))
            other_product = _product_key(other.get("product_name"))
            if policy_product and other_product and policy_product != other_product:
                continue
            return True
        elif (
            not policy.get("vehicle_id")
            and not other.get("vehicle_id")
            and policy.get("product_name")
            and _product_key(policy.get("product_name")) == _product_key(other.get("product_name"))
        ):
            return True
    return False


def build_sales_overview(
    requests: list[dict[str, Any]],
    sent_dates: dict[Any, date],
    policies: list[dict[str, Any]],
    today: date,
) -> dict[str, Any]:
    """Pure aggregation: easy to test without a database.

    requests: dicts with id, client_id, status, title.
    sent_dates: request id -> earliest date an active offer was handed to the client.
    policies: dicts for issued/active policies with end_date and identifiers.
    """
    counts = {status: 0 for status, _ in ACTIVE_STAGES}
    for request in requests:
        if request["status"] in counts:
            counts[request["status"]] += 1
    stages = [
        {"status": status, "label": label, "count": counts[status]} for status, label in ACTIVE_STAGES
    ]

    waiting = []
    for request in requests:
        if request["status"] != "awaiting_payment":
            continue
        sent = sent_dates.get(request["id"])
        waiting.append(
            {
                "request_id": request["id"],
                "client_id": request["client_id"],
                "title": request["title"],
                "days_waiting": max((today - sent).days, 0) if sent else None,
            }
        )
    # Longest waiting first; requests without a recorded hand-over date go last.
    waiting.sort(key=lambda item: (item["days_waiting"] is None, -(item["days_waiting"] or 0)))

    horizon = today + timedelta(days=EXPIRING_WITHIN_DAYS)
    expiring = [
        {
            "policy_number": policy["policy_number"],
            "insurer_name": policy["insurer_name"],
            "end_date": policy["end_date"],
            "days_left": (policy["end_date"] - today).days,
            "client_id": policy["client_id"],
            "request_id": policy["request_id"],
        }
        for policy in policies
        if today <= policy["end_date"] <= horizon and not policy.get("renewed")
    ]
    expiring.sort(key=lambda item: item["days_left"])

    return {
        "stages": stages,
        "active_total": sum(counts.values()),
        "awaiting": {"count": len(waiting), "items": waiting[:LIST_LIMIT]},
        "expiring": {
            "count": len(expiring),
            "items": expiring[:LIST_LIMIT],
            "within_days": EXPIRING_WITHIN_DAYS,
        },
    }


def get_sales_overview(session: Session, today: date | None = None) -> dict[str, Any]:
    today = today or date.today()
    request_rows = session.execute(
        select(
            InsuranceRequest.id,
            InsuranceRequest.client_id,
            InsuranceRequest.status,
            InsuranceRequest.title,
        ).where(InsuranceRequest.status.in_([status for status, _ in ACTIVE_STAGES]))
    ).all()
    requests = [
        {"id": r.id, "client_id": r.client_id, "status": r.status, "title": r.title}
        for r in request_rows
    ]

    sent_dates: dict[Any, date] = {}
    awaiting_ids = [r["id"] for r in requests if r["status"] == "awaiting_payment"]
    if awaiting_ids:
        for request_id, sent_at in session.execute(
            select(InsuranceQuote.request_id, InsuranceQuote.sent_to_client_at).where(
                InsuranceQuote.request_id.in_(awaiting_ids),
                InsuranceQuote.sent_to_client_at.is_not(None),
                InsuranceQuote.status.in_(("offered", "selected")),
            )
        ):
            sent_day = sent_at.date()
            if request_id not in sent_dates or sent_day < sent_dates[request_id]:
                sent_dates[request_id] = sent_day

    policy_rows = session.execute(
        select(
            IssuedPolicy.id,
            IssuedPolicy.vehicle_id,
            IssuedPolicy.product_name,
            IssuedPolicy.policy_number,
            IssuedPolicy.insurer_name,
            IssuedPolicy.end_date,
            IssuedPolicy.client_id,
            IssuedPolicy.request_id,
        ).where(
            IssuedPolicy.status.in_(("issued", "active")),
            IssuedPolicy.end_date >= today,
            IssuedPolicy.end_date <= today + timedelta(days=EXPIRING_WITHIN_DAYS),
        )
    ).all()
    later_rows = []
    if policy_rows:
        later_rows = session.execute(
            select(
                IssuedPolicy.id,
                IssuedPolicy.vehicle_id,
                IssuedPolicy.product_name,
                IssuedPolicy.client_id,
                IssuedPolicy.end_date,
            ).where(
                IssuedPolicy.status.in_(("issued", "active")),
                IssuedPolicy.client_id.in_({p.client_id for p in policy_rows}),
                IssuedPolicy.end_date > today,
            )
        ).all()
    later = [
        {"id": r.id, "vehicle_id": r.vehicle_id, "product_name": r.product_name,
         "client_id": r.client_id, "end_date": r.end_date}
        for r in later_rows
    ]
    policies = [
        {
            "id": p.id,
            "vehicle_id": p.vehicle_id,
            "product_name": p.product_name,
            "renewed": is_renewed(
                {"id": p.id, "vehicle_id": p.vehicle_id, "product_name": p.product_name,
                 "client_id": p.client_id, "end_date": p.end_date},
                later,
            ),
            "policy_number": p.policy_number,
            "insurer_name": p.insurer_name,
            "end_date": p.end_date,
            "client_id": p.client_id,
            "request_id": p.request_id,
        }
        for p in policy_rows
    ]

    overview = build_sales_overview(requests, sent_dates, policies, today)

    client_ids = {item["client_id"] for key in ("awaiting", "expiring") for item in overview[key]["items"]}
    names: dict[Any, str] = {}
    if client_ids:
        for client in session.scalars(select(Client).where(Client.id.in_(client_ids))):
            names[client.id] = (
                " ".join(
                    part for part in (client.last_name, client.first_name, client.middle_name) if part
                )
                or "Без имени"
            )
    for key in ("awaiting", "expiring"):
        for item in overview[key]["items"]:
            item["client_name"] = names.get(item["client_id"], "Без имени")
    return overview
