"""The whole portfolio (clients, policies, requests) as an Excel-friendly ZIP of CSV files.

Excel opens each ``*.csv`` directly: UTF-8 with BOM, «;» delimiter, Russian decimal comma.
The archive is produced from data only, so it is testable without a database.
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, ClientContact, InsuranceRequest, IssuedPolicy, Vehicle

CLIENT_TYPES = {"person": "Физическое лицо", "individual": "Физическое лицо",
                "company": "Юридическое лицо", "organization": "Юридическое лицо"}
CONTACT_TYPES = {"phone": "Телефон", "email": "E-mail"}
REQUEST_STATUSES = {
    "draft": "Черновик", "calculating": "На расчёте",
    "awaiting_documents": "Ожидает документы", "underwriting": "Андеррайтинг",
    "awaiting_payment": "Ожидает оплаты", "issued": "Полис выпущен",
    "refused": "Отклонена агентом", "cancelled": "Отменена клиентом",
}
INSURANCE_TYPES = {
    "osago": "ОСАГО", "kasko": "КАСКО", "mortgage": "Ипотечное страхование",
    "accident": "От несчастного случая", "travel": "Путешествия", "property": "Имущество",
    "dms": "ДМС", "ifl": "ИФЛ", "vzr": "ВЗР", "other": "Другое",
}
SOURCES = {
    "manual": "Вручную", "telegram": "Telegram", "max": "MAX", "whatsapp": "WhatsApp",
    "phone": "Телефон", "email": "Email", "renewal": "Пролонгация", "other": "Другое",
}
POLICY_STATUSES = {"issued": "Выдан", "active": "Действует", "expired": "Истёк",
                   "cancelled": "Отменён"}
PAYMENT_STATUSES = {"unpaid": "Не оплачен", "partial": "Частично оплачен", "paid": "Оплачен",
                    "refunded": "Возврат"}

CLIENTS_HEADER = ["Клиент", "Тип", "Дата рождения", "Телефон", "E-mail", "Паспорт",
                  "Кем выдан", "Код подразделения", "Комментарий", "Создан"]
POLICIES_HEADER = ["Клиент", "Страховая", "Продукт", "Номер полиса", "Статус", "Оплата",
                   "Премия, ₽", "Дата выдачи", "Начало", "Окончание", "Автомобиль", "Заметки",
                   "Источник"]
REQUESTS_HEADER = ["Клиент", "Заявка", "Вид страхования", "Статус", "Канал", "Начало",
                   "Окончание", "Создана"]

README_TEXT = (
    "Портфель Auto Insurer CRM\r\n"
    "==========================\r\n\r\n"
    "В архиве три таблицы; каждую можно открыть в Excel двойным щелчком:\r\n"
    "- clients.csv — клиенты и контакты;\r\n"
    "- policies.csv — выданные полисы;\r\n"
    "- requests.csv — заявки.\r\n\r\n"
    "Файлы в кодировке UTF-8 с разделителем «;»; русская десятичная запятая в суммах.\r\n"
)


def _text(value: Any) -> str:
    """Plain cell text; a leading = @ + - would be executed by Excel as a formula.

    A sign followed by a digit is left alone: «+79123456789» is a phone, not a formula.
    """
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    if text[0] in ("=", "@", "\t", "\r"):
        return "'" + text
    if text[0] in ("+", "-") and not (len(text) > 1 and text[1].isdigit()):
        return "'" + text
    return text


def _date(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.strftime("%d.%m.%Y")
    return ""


def _money(value: Any) -> str:
    if value is None:
        return ""
    return f"{Decimal(value):.2f}".replace(".", ",")


def _person_name(last: str | None, first: str | None, middle: str | None) -> str:
    return " ".join(part for part in (last, first, middle) if part)


def _vehicle_title(vehicle: dict[str, Any] | None) -> str:
    if not vehicle:
        return ""
    parts = [vehicle.get("make"), vehicle.get("model")]
    title = " ".join(str(part) for part in parts if part)
    year = vehicle.get("year")
    if year:
        title = f"{title}, {year}" if title else str(year)
    plate = vehicle.get("registration_number")
    if plate:
        title = f"{title} · {plate}" if title else str(plate)
    return title


def _csv(header: list[str], rows: list[list[str]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    writer.writerows(rows)
    return "\ufeff" + out.getvalue()


def build_clients_csv(rows: list[dict[str, Any]]) -> str:
    table = []
    for row in rows:
        passport = " ".join(
            part for part in (_text(row.get("passport_series")), _text(row.get("passport_number")))
            if part
        )
        table.append([
            _text(row.get("name")),
            _text(CLIENT_TYPES.get(row.get("client_type"), row.get("client_type"))),
            _date(row.get("birth_date")),
            _text(row.get("phone")),
            _text(row.get("email")),
            _text(passport),
            _text(row.get("passport_issued_by")),
            _text(row.get("passport_department_code")),
            _text(row.get("comment")),
            _date(row.get("created_at")),
        ])
    return _csv(CLIENTS_HEADER, table)


def build_policies_csv(rows: list[dict[str, Any]]) -> str:
    table = []
    for row in rows:
        table.append([
            _text(row.get("client_name")),
            _text(row.get("insurer_name")),
            _text(row.get("product_name")),
            _text(row.get("policy_number")),
            _text(POLICY_STATUSES.get(row.get("status"), row.get("status"))),
            _text(PAYMENT_STATUSES.get(row.get("payment_status"), row.get("payment_status"))),
            _money(row.get("premium_amount")),
            _date(row.get("issued_at")),
            _date(row.get("start_date")),
            _date(row.get("end_date")),
            _text(_vehicle_title(row.get("vehicle"))),
            _text(row.get("notes")),
            "Внешний" if row.get("source") == "external" else "CRM",
        ])
    return _csv(POLICIES_HEADER, table)


def build_requests_csv(rows: list[dict[str, Any]]) -> str:
    table = []
    for row in rows:
        table.append([
            _text(row.get("client_name")),
            _text(row.get("title")),
            _text(INSURANCE_TYPES.get(row.get("insurance_type"), row.get("insurance_type"))),
            _text(REQUEST_STATUSES.get(row.get("status"), row.get("status"))),
            _text(SOURCES.get(row.get("source"), row.get("source"))),
            _date(row.get("start_date")),
            _date(row.get("end_date")),
            _date(row.get("created_at")),
        ])
    return _csv(REQUESTS_HEADER, table)


def build_portfolio_archive(
    clients: list[dict[str, Any]],
    policies: list[dict[str, Any]],
    requests: list[dict[str, Any]],
) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", README_TEXT)
        archive.writestr("clients.csv", build_clients_csv(clients))
        archive.writestr("policies.csv", build_policies_csv(policies))
        archive.writestr("requests.csv", build_requests_csv(requests))
    return buffer.getvalue()


def _client_names(session: Session) -> dict[UUID, str]:
    return {
        client.id: _person_name(client.last_name, client.first_name, client.middle_name)
        or (client.organization_name or "")
        for client in session.scalars(select(Client)).all()
    }


def _contact_maps(session: Session) -> tuple[dict[UUID, str], dict[UUID, str]]:
    phones: dict[UUID, str] = {}
    emails: dict[UUID, str] = {}
    contacts = session.scalars(
        select(ClientContact).where(ClientContact.archived_at.is_(None))
    ).all()
    for contact in sorted(contacts, key=lambda item: (not item.is_primary, item.created_at or 0)):
        target = phones if contact.contact_type == "phone" else emails
        if contact.contact_type in CONTACT_TYPES and contact.client_id not in target:
            target[contact.client_id] = contact.value
    return phones, emails


def _vehicle_map(session: Session, policy_rows: list[IssuedPolicy]) -> dict[UUID, dict[str, Any]]:
    ids = {policy.vehicle_id for policy in policy_rows if policy.vehicle_id}
    if not ids:
        return {}
    vehicles = session.scalars(select(Vehicle).where(Vehicle.id.in_(ids))).all()
    return {
        vehicle.id: {
            "make": vehicle.make,
            "model": vehicle.model,
            "year": vehicle.year,
            "registration_number": vehicle.registration_number,
        }
        for vehicle in vehicles
    }


def build_portfolio_zip(session: Session) -> bytes:
    names = _client_names(session)
    phones, emails = _contact_maps(session)
    client_rows = []
    for client in session.scalars(select(Client).order_by(Client.created_at)).all():
        client_rows.append({
            "name": _person_name(client.last_name, client.first_name, client.middle_name)
            or client.organization_name or "",
            "client_type": client.client_type,
            "birth_date": client.birth_date,
            "phone": phones.get(client.id, ""),
            "email": emails.get(client.id, ""),
            "passport_series": client.passport_series,
            "passport_number": client.passport_number,
            "passport_issued_by": client.passport_issued_by,
            "passport_department_code": client.passport_department_code,
            "comment": client.comment,
            "created_at": client.created_at,
        })

    policies = session.scalars(
        select(IssuedPolicy).order_by(IssuedPolicy.end_date.desc())
    ).all()
    vehicles = _vehicle_map(session, list(policies))
    policy_rows = [
        {
            "client_name": names.get(policy.client_id, ""),
            "insurer_name": policy.insurer_name,
            "product_name": policy.product_name,
            "policy_number": policy.policy_number,
            "status": policy.status,
            "payment_status": policy.payment_status,
            "premium_amount": policy.premium_amount,
            "issued_at": policy.issued_at,
            "start_date": policy.start_date,
            "end_date": policy.end_date,
            "vehicle": vehicles.get(policy.vehicle_id),
            "notes": policy.notes,
            "source": getattr(policy, "source", "crm"),
        }
        for policy in policies
    ]

    requests = session.scalars(
        select(InsuranceRequest).order_by(InsuranceRequest.created_at.desc())
    ).all()
    request_rows = [
        {
            "client_name": names.get(request.client_id, ""),
            "title": request.title,
            "insurance_type": request.insurance_type,
            "status": request.status,
            "source": request.source,
            "start_date": request.start_date,
            "end_date": request.end_date,
            "created_at": request.created_at,
        }
        for request in requests
    ]

    return build_portfolio_archive(client_rows, policy_rows, request_rows)
