"""One search across clients, requests and policies.

The dashboard already searched clients by name, phone, VIN and plate. This adds the two things an agent
looks for just as often: a request by its title and a policy by its number or insurer.
"""
from __future__ import annotations

from sqlalchemy import exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from ..models import (
    Client,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RequestObject,
    RequestParticipant,
    Vehicle,
)
from ..schemas import SearchResultRead
from .clients import search_clients

INSURANCE_TYPE_LABELS = {
    "osago": "ОСАГО",
    "kasko": "КАСКО",
    "mortgage": "Ипотечное страхование",
    "accident": "НС",
    "travel": "Путешествия",
    "property": "ИФЛ",
    "dms": "ДМС",
    "ifl": "ИФЛ",
    "vzr": "ВЗР",
    "other": "Страхование",
}


def _person_name(last: str | None, first: str | None, middle: str | None) -> str:
    return " ".join(part for part in (last, first, middle) if part).strip() or "Без имени"


def _client_display_name(
    client_type: str | None,
    organization_name: str | None,
    last: str | None,
    first: str | None,
    middle: str | None,
) -> str:
    if client_type == "organization" and organization_name:
        return organization_name
    return " ".join(part for part in (last, first, middle) if part).strip() or "Без имени"


def _vehicle_label(
    make: str | None, model: str | None, plate: str | None, vin: str | None
) -> str:
    return " ".join(part for part in (make, model, plate or vin) if part)


def request_results(session: Session, text: str, limit: int) -> list[SearchResultRead]:
    pattern = f"%{text}%"
    participant = aliased(Client)
    participant_match = exists(
        select(1)
        .select_from(RequestParticipant)
        .join(participant, participant.id == RequestParticipant.client_id)
        .where(
            RequestParticipant.request_id == InsuranceRequest.id,
            or_(
                participant.last_name.ilike(pattern),
                participant.first_name.ilike(pattern),
                participant.middle_name.ilike(pattern),
                participant.organization_name.ilike(pattern),
            ),
        )
    )
    vehicle_match = exists(
        select(1)
        .select_from(RequestObject)
        .join(InsuredObject, InsuredObject.id == RequestObject.insured_object_id)
        .join(Vehicle, Vehicle.id == InsuredObject.vehicle_id)
        .where(
            RequestObject.request_id == InsuranceRequest.id,
            or_(
                Vehicle.make.ilike(pattern),
                Vehicle.model.ilike(pattern),
                Vehicle.registration_number.ilike(pattern),
                Vehicle.vin.ilike(pattern),
            ),
        )
    )
    conditions = [
        InsuranceRequest.title.ilike(pattern),
        InsuranceRequest.comment.ilike(pattern),
        Client.last_name.ilike(pattern),
        Client.first_name.ilike(pattern),
        Client.middle_name.ilike(pattern),
        Client.organization_name.ilike(pattern),
        participant_match,
        vehicle_match,
    ]
    folded = text.casefold()
    matching_types = [
        code
        for code, label in INSURANCE_TYPE_LABELS.items()
        if folded in label.casefold() or folded in code.casefold()
    ]
    if matching_types:
        conditions.append(InsuranceRequest.insurance_type.in_(matching_types))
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
        .where(or_(*conditions))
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
                title=title or "Задача",
                subtitle=client_name,
                url=f"/requests/{request_id}",
                match_type="Задача",
                match_value=title or "",
            )
        )
    return results


def policy_results(session: Session, text: str, limit: int) -> list[SearchResultRead]:
    compact = "".join(text.split())
    pattern = f"%{text}%"
    rows = session.execute(
        select(
            IssuedPolicy.id,
            IssuedPolicy.request_id,
            IssuedPolicy.client_id,
            IssuedPolicy.insurer_name,
            IssuedPolicy.product_name,
            IssuedPolicy.policy_number,
            Client.client_type,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
            Client.organization_name,
            Vehicle.make,
            Vehicle.model,
            Vehicle.registration_number,
            Vehicle.vin,
        )
        .join(Client, Client.id == IssuedPolicy.client_id)
        .outerjoin(Vehicle, Vehicle.id == IssuedPolicy.vehicle_id)
        .outerjoin(InsuranceRequest, InsuranceRequest.id == IssuedPolicy.request_id)
        .where(
            or_(
                IssuedPolicy.policy_number.ilike(pattern),
                func.replace(IssuedPolicy.policy_number, " ", "").ilike(f"%{compact}%"),
                IssuedPolicy.insurer_name.ilike(pattern),
                IssuedPolicy.product_name.ilike(pattern),
                Client.last_name.ilike(pattern),
                Client.first_name.ilike(pattern),
                Client.middle_name.ilike(pattern),
                Client.organization_name.ilike(pattern),
                InsuranceRequest.title.ilike(pattern),
                Vehicle.make.ilike(pattern),
                Vehicle.model.ilike(pattern),
                Vehicle.registration_number.ilike(pattern),
                func.replace(Vehicle.registration_number, " ", "").ilike(f"%{compact}%"),
                Vehicle.vin.ilike(pattern),
            )
        )
        .order_by(IssuedPolicy.end_date.desc())
        .limit(limit)
    ).all()
    results = []
    folded = text.casefold()
    compact_folded = compact.casefold()
    for (
        policy_id,
        request_id,
        client_id,
        insurer,
        product,
        number,
        client_type,
        last,
        first,
        middle,
        organization_name,
        make,
        model,
        plate,
        vin,
    ) in rows:
        client_name = _client_display_name(client_type, organization_name, last, first, middle)
        number_text = number or ""
        vehicle_text = _vehicle_label(make, model, plate, vin)
        number_matched = bool(number_text) and (
            folded in number_text.casefold()
            or (bool(compact_folded) and compact_folded in "".join(number_text.split()).casefold())
        )
        vehicle_matched = any(
            folded in (value or "").casefold()
            for value in (make, model, plate, vin)
        ) or (
            bool(compact_folded)
            and bool(plate)
            and compact_folded in "".join(plate.split()).casefold()
        )
        client_matched = any(
            folded in (value or "").casefold()
            for value in (client_name, last, first, middle, organization_name)
        )
        insurer_matched = folded in (insurer or "").casefold()
        product_matched = folded in (product or "").casefold()
        if number_matched:
            match_type, match_value = "Номер полиса", number_text
        elif vehicle_matched:
            match_type, match_value = "Автомобиль", vehicle_text
        elif client_matched:
            match_type, match_value = "Клиент", client_name
        elif insurer_matched:
            match_type, match_value = "Страховая", insurer
        elif product_matched:
            match_type, match_value = "Продукт", product or ""
        else:
            match_type, match_value = "Страховая", insurer or ""
        if number_text:
            subtitle = f"№ {number_text} — {client_name}"
        else:
            subtitle = f"{insurer} — {client_name}"
        if vehicle_text:
            subtitle += f" · {vehicle_text}"
        url = f"/requests/{request_id}" if request_id else f"/clients?open={client_id}"
        results.append(
            SearchResultRead(
                kind="policy",
                id=policy_id,
                title=f"{insurer} · {product}" if product else insurer,
                subtitle=subtitle,
                url=url,
                match_type=match_type,
                match_value=match_value,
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
