"""One search across clients, requests and policies.

The dashboard already searched clients by name, phone, VIN and plate. This adds the two things an agent
looks for just as often: a request by its title and a policy by its number or insurer.
"""
from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest, IssuedPolicy
from ..schemas import SearchResultRead
from .clients import search_clients


def _person_name(last: str | None, first: str | None, middle: str | None) -> str:
    return " ".join(part for part in (last, first, middle) if part).strip() or "Без имени"


def request_results(session: Session, text: str, limit: int) -> list[SearchResultRead]:
    rows = session.execute(
        select(
            InsuranceRequest.id,
            InsuranceRequest.title,
            InsuranceRequest.client_id,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
        )
        .join(Client, Client.id == InsuranceRequest.client_id)
        .where(InsuranceRequest.title.ilike(f"%{text}%"))
        .order_by(InsuranceRequest.created_at.desc())
        .limit(limit)
    ).all()
    results = []
    for request_id, title, client_id, last, first, middle in rows:
        client_name = _person_name(last, first, middle)
        results.append(
            SearchResultRead(
                kind="request",
                id=request_id,
                title=title or "Заявка",
                subtitle=client_name,
                url=f"/clients?open={client_id}&request={request_id}",
                match_type="Заявка",
                match_value=title or "",
            )
        )
    return results


def policy_results(session: Session, text: str, limit: int) -> list[SearchResultRead]:
    compact = "".join(text.split())
    rows = session.execute(
        select(
            IssuedPolicy.id,
            IssuedPolicy.request_id,
            IssuedPolicy.client_id,
            IssuedPolicy.insurer_name,
            IssuedPolicy.product_name,
            IssuedPolicy.policy_number,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
        )
        .join(Client, Client.id == IssuedPolicy.client_id)
        .where(
            or_(
                IssuedPolicy.policy_number.ilike(f"%{text}%"),
                func.replace(IssuedPolicy.policy_number, " ", "").ilike(f"%{compact}%"),
                IssuedPolicy.insurer_name.ilike(f"%{text}%"),
            )
        )
        .order_by(IssuedPolicy.end_date.desc())
        .limit(limit)
    ).all()
    results = []
    for (
        policy_id, request_id, client_id, insurer, product, number, last, first, middle
    ) in rows:
        client_name = _person_name(last, first, middle)
        number_text = number or ""
        matched_number = bool(compact) and compact.lower() in number_text.replace(" ", "").lower()
        if number_text:
            subtitle = f"№ {number_text} — {client_name}"
        else:
            subtitle = f"{insurer} — {client_name}"
        url = f"/clients?open={client_id}"
        if request_id:
            url += f"&request={request_id}"
        results.append(
            SearchResultRead(
                kind="policy",
                id=policy_id,
                title=f"{insurer} · {product}" if product else insurer,
                subtitle=subtitle,
                url=url,
                match_type="Номер полиса" if matched_number else "Страховая",
                match_value=number_text if matched_number else insurer,
            )
        )
    return results


def search_everything(session: Session, query: str, *, limit: int = 20) -> list[SearchResultRead]:
    text = " ".join(query.split())
    if len(text) < 2:
        return []
    results: list[SearchResultRead] = []
    for item in search_clients(session, text, limit=limit):
        results.append(
            SearchResultRead(
                kind="client",
                id=item.id,
                title=item.name,
                subtitle=f"{item.match_type}: {item.match_value}",
                url=f"/clients?open={item.id}",
                match_type=item.match_type,
                match_value=item.match_value,
            )
        )
    if len(results) < limit:
        results.extend(request_results(session, text, limit - len(results)))
    if len(results) < limit:
        results.extend(policy_results(session, text, limit - len(results)))
    return results[:limit]
