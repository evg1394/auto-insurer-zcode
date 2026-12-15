"""Import clients and tasks from CSV/XLSX with configurable column mapping."""
from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID, uuid4
from xml.etree import ElementTree

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..models import Client, ClientContact, InsuranceRequest, Task
from ..paths import data_path
from ..schemas import (
    ClientAddressCreate,
    ClientContactCreate,
    ClientCreate,
    ClientUpdate,
    TaskCreate,
)
from .client_addresses import create_client_address, list_client_addresses
from .clients import create_client, get_client, update_client
from .tasks import create_task

IMPORT_DIR = data_path("imports")
MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 5000
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
DATE_FORMATS = (
    "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y.%m.%d", "%d.%m.%y",
    "%d.%m.%Y %H:%M", "%d.%m.%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d.%m.%y %H:%M",
)


@dataclass(frozen=True)
class ParsedTable:
    headers: list[str]
    rows: list[list[str]]
    delimiter: str | None = None
    encoding: str | None = None


@dataclass(frozen=True)
class ImportField:
    key: str
    label: str
    synonyms: tuple[str, ...]
    kind: str = "text"
    required: bool = False


CLIENT_FIELDS = (
    ImportField("last_name", "Фамилия", ("фамилия", "last name", "surname", "lastname")),
    ImportField("first_name", "Имя", ("имя", "first name", "name", "firstname")),
    ImportField("middle_name", "Отчество", ("отчество", "middle name", "patronymic")),
    ImportField("organization_name", "Организация", ("организация", "компания", "название", "organization", "company")),
    ImportField("birth_date", "Дата рождения", ("дата рождения", "др", "birth", "birthdate", "birthday"), "date"),
    ImportField("phone", "Телефон", ("телефон", "мобильный", "phone", "mobile", "тел")),
    ImportField("email", "E-mail", ("email", "e-mail", "почта", "мейл", "mail")),
    ImportField("address", "Адрес", ("адрес", "address", "адрес регистрации", "адрес проживания", "address line")),
    ImportField("passport_series", "Серия паспорта", ("серия", "серия паспорта", "passport series", "паспорт серия")),
    ImportField("passport_number", "Номер паспорта", ("номер паспорта", "паспорт", "passport", "passport number")),
    ImportField("passport_issue_date", "Дата выдачи паспорта", ("дата выдачи", "выдан", "issue date"), "date"),
    ImportField("passport_issued_by", "Кем выдан", ("кем выдан", "issued by")),
    ImportField("comment", "Комментарий", ("комментарий", "примечание", "описание", "comment", "notes")),
)

TASK_FIELDS = (
    ImportField("title", "Название задачи", ("задача", "название", "тема", "title", "task", "name"), required=True),
    ImportField("description", "Описание", ("описание", "комментарий", "description", "comment", "notes")),
    ImportField("due_date", "Срок", ("срок", "дата", "окончание", "дедлайн", "due", "due date", "deadline"), "date"),
    ImportField("start_date", "Дата начала", ("начало", "start", "start date"), "date"),
    ImportField("task_type", "Тип", ("тип", "категория", "type", "category")),
    ImportField("client_phone", "Телефон клиента", ("телефон", " phone", "мобильный", "client phone"), "phone"),
    ImportField("client_email", "E-mail клиента", ("email", "почта", "client email")),
    ImportField("client_name", "ФИО клиента", ("фио", "клиент", "контакт", "client", "client name", "contact")),
)

DEAL_FIELDS = (
    ImportField("title", "Название сделки", ("название", "сделка", "title", "deal"), required=True),
    ImportField("client_name", "Контакт", ("контакт", "клиент", "contact", "client"), required=True),
    ImportField("stage", "Этап", ("этап", "статус", "stage", "status")),
    ImportField("amount", "Стоимость", ("стоимость", "сумма", "amount", "price")),
    ImportField("close_date", "Дата закрытия", ("дата закрытия", "дата", "close date", "closed"), "date"),
    ImportField("description", "Описание", ("описание", "комментарий", "description", "notes")),
    ImportField("failure_reason", "Причина провала", ("причина провала", "причина", "reason")),
    ImportField("deal_id", "ID сделки", ("id", "номер", "deal id", "идентификатор")),
)

FIELDS = {"clients": CLIENT_FIELDS, "tasks": TASK_FIELDS, "deals": DEAL_FIELDS}
KIND_LABELS = {"clients": "Клиенты", "tasks": "Задачи", "deals": "Сделки"}

TASK_TYPE_ALIASES = {
    "задача": "general", "звонок": "general", "встреча": "general",
    "продление": "renewal", "связаться": "follow_up", "связь": "follow_up",
    "general": "general", "renewal": "renewal", "follow_up": "follow_up",
}


def _norm_header(value: str) -> str:
    return re.sub(r"[^a-zа-я0-9]+", " ", value.lower().replace("ё", "е")).strip()


def _tokens(value: str) -> set[str]:
    return set(_norm_header(value).split())


def _unique_headers(raw: list[str]) -> list[str]:
    headers: list[str] = []
    seen: dict[str, int] = {}
    for index, value in enumerate(raw, 1):
        name = (value or "").strip() or f"Колонка {index}"
        key = name.lower()
        if key in seen:
            seen[key] += 1
            name = f"{name} ({seen[key]})"
        else:
            seen[key] = 1
        headers.append(name)
    return headers


def _decode(data: bytes, encoding: str = "auto") -> tuple[str, str]:
    candidates = [encoding] if encoding and encoding != "auto" else ["utf-8-sig", "utf-16", "cp1251"]
    for candidate in candidates:
        try:
            return data.decode(candidate), candidate
        except (UnicodeDecodeError, LookupError):
            continue
    return data.decode("utf-8", errors="replace"), "utf-8"


def _delimiter(text: str, requested: str = "auto") -> str:
    if requested and requested != "auto":
        return requested
    sample = "\n".join(text.splitlines()[:5])
    counts = {value: sample.count(value) for value in (";", ",", "\t", "|")}
    best = max(counts, key=counts.get)
    return best if counts[best] else ";"


def parse_csv(data: bytes, delimiter: str = "auto", encoding: str = "auto") -> ParsedTable:
    text, used_encoding = _decode(data, encoding)
    used_delimiter = _delimiter(text, delimiter)
    reader = csv.reader(io.StringIO(text), delimiter=used_delimiter)
    raw = [row for row in reader if any(cell.strip() for cell in row)]
    if not raw:
        return ParsedTable([], [], used_delimiter, used_encoding)
    headers = _unique_headers(raw[0])
    rows = [(row + [""] * len(headers))[: len(headers)] for row in raw[1 : MAX_ROWS + 1]]
    return ParsedTable(headers, rows, used_delimiter, used_encoding)


def _col_index(reference: str) -> int:
    letters = re.match(r"([A-Z]+)", reference or "A")
    if not letters:
        return 0
    index = 0
    for char in letters.group(1):
        index = index * 26 + (ord(char) - 64)
    return index - 1


def _excel_date(serial: float) -> str:
    value = datetime(1899, 12, 30) + timedelta(days=serial)
    return value.strftime("%d.%m.%Y")


def _xlsx_date_styles(archive: zipfile.ZipFile) -> set[int]:
    try:
        root = ElementTree.fromstring(archive.read("xl/styles.xml"))
    except (KeyError, ElementTree.ParseError):
        return set()
    custom: dict[int, str] = {}
    for fmt in root.findall(".//m:numFmts/m:numFmt", NS):
        custom[int(fmt.get("numFmtId", "0"))] = fmt.get("formatCode", "")
    date_ids = set(range(14, 23)) | set(range(45, 48))
    result: set[int] = set()
    for index, xf in enumerate(root.findall(".//m:cellXfs/m:xf", NS)):
        fmt_id = int(xf.get("numFmtId", "0"))
        code = custom.get(fmt_id, "").lower()
        if fmt_id in date_ids or ("y" in code and ("m" in code or "d" in code)):
            result.add(index)
    return result


def parse_xlsx(data: bytes) -> ParsedTable:
    archive = zipfile.ZipFile(io.BytesIO(data))
    shared: list[str] = []
    if "xl/sharedStrings.xml" in archive.namelist():
        root = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        for item in root.findall("m:si", NS):
            shared.append("".join(node.text or "" for node in item.iter(f"{{{NS['m']}}}t")))
    date_styles = _xlsx_date_styles(archive)
    sheets = sorted(
        name for name in archive.namelist()
        if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
    )
    if not sheets:
        return ParsedTable([], [])
    root = ElementTree.fromstring(archive.read(sheets[0]))
    table: list[list[str]] = []
    for row in root.findall(".//m:sheetData/m:row", NS):
        values: dict[int, str] = {}
        for cell in row.findall("m:c", NS):
            ref = cell.get("r", "A1")
            column = _col_index(ref)
            kind = cell.get("t")
            if kind == "inlineStr":
                value = "".join(node.text or "" for node in cell.iter(f"{{{NS['m']}}}t"))
            else:
                node = cell.find("m:v", NS)
                value = node.text if node is not None and node.text is not None else ""
            if kind == "s" and value:
                try:
                    value = shared[int(value)]
                except (ValueError, IndexError):
                    value = ""
            elif kind == "b":
                value = "Да" if value == "1" else "Нет"
            style = cell.get("s")
            if value and style and style.isdigit() and int(style) in date_styles:
                try:
                    value = _excel_date(float(value))
                except ValueError:
                    pass
            values[column] = value
        if not values:
            continue
        width = max(values) + 1
        table.append([values.get(index, "") for index in range(width)])
        if len(table) > MAX_ROWS + 1:
            break
    if not table:
        return ParsedTable([], [])
    headers = _unique_headers(table[0])
    rows = [(row + [""] * len(headers))[: len(headers)] for row in table[1:]]
    return ParsedTable(headers, rows)


def parse_import_file(filename: str, data: bytes, delimiter: str = "auto", encoding: str = "auto") -> ParsedTable:
    lower = (filename or "").lower()
    if lower.endswith(".xlsx"):
        return parse_xlsx(data)
    if lower.endswith(".xls"):
        raise ValueError("Старый формат .xls не поддерживается: сохраните файл как .xlsx или .csv.")
    if lower.endswith((".csv", ".txt")) or not lower:
        return parse_csv(data, delimiter, encoding)
    raise ValueError("Поддерживаются файлы .csv и .xlsx.")


def suggest_mapping(headers: list[str], kind: str) -> dict[str, str]:
    fields = FIELDS[kind]
    normalized = [_norm_header(header) for header in headers]
    used: set[int] = set()
    mapping: dict[str, str] = {}
    for item in fields:
        synonym_tokens = [_tokens(value) for value in (item.label, *item.synonyms)]
        match = None
        for index, header in enumerate(normalized):
            if index in used:
                continue
            header_tokens = set(header.split())
            if any(tokens and tokens <= header_tokens for tokens in synonym_tokens):
                match = index
                break
        if match is None:
            continue
        mapping[item.key] = headers[match]
        used.add(match)
    return mapping


def _text(value: Any) -> str:
    return str(value or "").strip()


def parse_date(value: Any) -> date | None:
    text = _text(value)
    if not text:
        return None
    if re.fullmatch(r"\d{5}(\.\d+)?", text):
        return datetime.strptime(_excel_date(float(text)), "%d.%m.%Y").date()
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text[:10], fmt).date()
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        return None


def normalize_phone(value: Any) -> str | None:
    digits = re.sub(r"\D", "", _text(value))
    if len(digits) == 10:
        return "+7" + digits
    if len(digits) == 11 and digits[0] in ("7", "8"):
        return "+7" + digits[1:]
    return None


def _parse_money(value: Any) -> Decimal | None:
    text = (str(value or "") or "").replace(" ", "").replace("\u00a0", "").replace(",", ".")
    if not text:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _email_ok(value: str) -> bool:
    return bool(re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value))


class Lookups:
    def __init__(self) -> None:
        self.phones: dict[str, UUID] = {}
        self.emails: dict[str, UUID] = {}
        self.passports: dict[str, UUID] = {}
        self.names: dict[str, UUID] = {}
        self.last_names: dict[str, list[UUID]] = {}

    def add(self, client: Client) -> None:
        for contact in getattr(client, "contacts", []) or []:
            if contact.contact_type == "phone":
                phone = normalize_phone(contact.value)
                if phone:
                    self.phones[phone] = client.id
            elif contact.contact_type == "email":
                self.emails[(contact.value or "").strip().lower()] = client.id
        if client.passport_series or client.passport_number:
            self.passports[f"{client.passport_series or ''}|{client.passport_number or ''}"] = client.id
        if client.last_name:
            self.last_names.setdefault(client.last_name.strip().lower(), []).append(client.id)
        if client.last_name and client.first_name:
            birth = client.birth_date.isoformat() if client.birth_date else ""
            self.names[f"{client.last_name.lower()}|{client.first_name.lower()}|{birth}"] = client.id


def build_lookups(session: Session) -> Lookups:
    lookups = Lookups()
    clients = session.scalars(select(Client).options(selectinload(Client.contacts))).all()
    for client in clients:
        lookups.add(client)
    return lookups


def _row_value(row: list[str], headers: list[str], mapping: dict[str, str], key: str) -> str:
    column = mapping.get(key)
    if not column or column not in headers:
        return ""
    return _text(row[headers.index(column)]) if headers.index(column) < len(row) else ""


def _client_values(row: list[str], headers: list[str], mapping: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    values = {
        "last_name": _row_value(row, headers, mapping, "last_name") or None,
        "first_name": _row_value(row, headers, mapping, "first_name") or None,
        "middle_name": _row_value(row, headers, mapping, "middle_name") or None,
        "organization_name": _row_value(row, headers, mapping, "organization_name") or None,
        "passport_series": _row_value(row, headers, mapping, "passport_series") or None,
        "passport_number": _row_value(row, headers, mapping, "passport_number") or None,
        "passport_issued_by": _row_value(row, headers, mapping, "passport_issued_by") or None,
        "address": _row_value(row, headers, mapping, "address") or None,
        "comment": _row_value(row, headers, mapping, "comment") or None,
    }
    if not values["organization_name"] and not values["last_name"] and not values["first_name"]:
        errors.append("нет фамилии/имени или названия организации")
    for key in ("birth_date", "passport_issue_date"):
        raw = _row_value(row, headers, mapping, key)
        if raw:
            parsed = parse_date(raw)
            if parsed is None:
                errors.append(f"не распознана дата: {raw}")
            values[key] = parsed
        else:
            values[key] = None
    phone_raw = _row_value(row, headers, mapping, "phone")
    values["phone"] = normalize_phone(phone_raw) if phone_raw else None
    if phone_raw and not values["phone"]:
        errors.append(f"телефон не в формате +7: {phone_raw}")
    email_raw = _row_value(row, headers, mapping, "email")
    values["email"] = email_raw.lower() if email_raw else None
    if email_raw and not _email_ok(email_raw):
        errors.append(f"e-mail не распознан: {email_raw}")
    if values["address"] and len(values["address"]) > 500:
        errors.append("адрес длиннее 500 символов")
    return values, errors


def _find_duplicate(values: dict[str, Any], lookups: Lookups, match_by: str) -> UUID | None:
    if match_by == "none":
        return None
    checks: list[tuple[str, str | None]] = []
    if match_by in ("auto", "phone"):
        checks.append(("phone", values.get("phone")))
    if match_by in ("auto", "email"):
        checks.append(("email", values.get("email")))
    if match_by in ("auto", "passport") and (values.get("passport_series") or values.get("passport_number")):
        checks.append(("passport", f"{values.get('passport_series') or ''}|{values.get('passport_number') or ''}"))
    if match_by in ("auto", "name_birth") and values.get("last_name") and values.get("first_name"):
        birth = values["birth_date"].isoformat() if values.get("birth_date") else ""
        checks.append(("name", f"{values['last_name'].lower()}|{values['first_name'].lower()}|{birth}"))
    for kind, key in checks:
        if not key:
            continue
        found = getattr(lookups, {"phone": "phones", "email": "emails", "passport": "passports", "name": "names"}[kind]).get(key)
        if found:
            return found
    return None


def _task_values(row: list[str], headers: list[str], mapping: dict[str, str], options: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    title = _row_value(row, headers, mapping, "title")
    if not title:
        errors.append("пустое название задачи")
    default_due = int(options.get("default_due_days") or 7)
    today = date.today()
    start_raw = _row_value(row, headers, mapping, "start_date")
    due_raw = _row_value(row, headers, mapping, "due_date")
    due = parse_date(due_raw) if due_raw else None
    if not start_raw:
        # No start column: a past due date becomes an overdue task instead of an error.
        start = min(today, due) if due else today
    else:
        start = parse_date(start_raw)
        if start is None:
            errors.append(f"не распознана дата начала: {start_raw}")
    if due_raw and due is None:
        errors.append(f"не распознан срок: {due_raw}")
    if due is None:
        due = start + timedelta(days=default_due)
    if start and due and due < start:
        errors.append("срок раньше даты начала")
    return {
        "title": title,
        "description": _row_value(row, headers, mapping, "description") or None,
        "task_type": _task_type(_row_value(row, headers, mapping, "task_type"), options),
        "client_phone": normalize_phone(_row_value(row, headers, mapping, "client_phone")),
        "client_email": _row_value(row, headers, mapping, "client_email").lower() or None,
        "client_name": _row_value(row, headers, mapping, "client_name") or None,
        "start_date": start,
        "due_date": due,
    }, errors


def _task_type(raw: str, options: dict[str, Any]) -> str:
    value = (raw or "").strip().lower()
    mapped = TASK_TYPE_ALIASES.get(value)
    if mapped:
        return mapped
    return options.get("task_type") or "general"


def _client_by_contact(values: dict[str, Any], lookups: Lookups) -> UUID | None:
    if values.get("client_phone"):
        found = lookups.phones.get(values["client_phone"])
        if found:
            return found
    if values.get("client_email"):
        found = lookups.emails.get(values["client_email"])
        if found:
            return found
    name = (values.get("client_name") or "").strip().lower()
    if not name:
        return None
    parts = name.split()
    candidates = set(lookups.last_names.get(name, []))
    if not candidates and parts:
        candidates = set(lookups.last_names.get(parts[0], []))
    if len(candidates) == 1:
        return candidates.pop()
    if parts:
        matches = {client_id for key, client_id in lookups.names.items() if key.startswith(parts[0] + "|")}
        if len(matches) == 1:
            return matches.pop()
    return None


def _task_client(values: dict[str, Any], lookups: Lookups) -> UUID | None:
    return _client_by_contact(values, lookups)


def _deal_values(
    row: list[str], headers: list[str], mapping: dict[str, str]
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    title = _row_value(row, headers, mapping, "title")
    if not title:
        errors.append("пустое название сделки")
    close_raw = _row_value(row, headers, mapping, "close_date")
    close_date = parse_date(close_raw) if close_raw else None
    if close_raw and close_date is None:
        errors.append(f"не распознана дата закрытия: {close_raw}")
    values = {
        "title": title,
        "client_name": _row_value(row, headers, mapping, "client_name") or None,
        "stage": _row_value(row, headers, mapping, "stage") or None,
        "amount": _row_value(row, headers, mapping, "amount") or None,
        "close_date": close_date,
        "description": _row_value(row, headers, mapping, "description") or None,
        "failure_reason": _row_value(row, headers, mapping, "failure_reason") or None,
        "deal_id": _row_value(row, headers, mapping, "deal_id") or None,
    }
    return values, errors


def _deal_insurance_type(values: dict[str, Any]) -> str:
    text = f"{values.get('title') or ''} {values.get('description') or ''}".lower()
    if "осаго" in text:
        return "osago"
    if "каско" in text:
        return "kasko"
    if "ипотек" in text:
        return "mortgage"
    if "ифл" in text or "имуществ" in text or "квартир" in text:
        return "property"
    if "дмс" in text:
        return "dms"
    if "несчаст" in text or re.search(r"(^|\s)нс(\s|$)", text):
        return "accident"
    if "путешеств" in text or "взр" in text:
        return "travel"
    return "other"


def _deal_status(stage: str | None) -> str:
    value = (stage or "").lower()
    if "провал" in value or "отказ" in value or "не реализован" in value:
        return "refused"
    if "отмен" in value:
        return "cancelled"
    if "успешн" in value or "закрыт" in value or "выигран" in value:
        return "won"
    if "оплат" in value:
        return "awaiting_payment"
    if "документ" in value:
        return "awaiting_documents"
    if "андеррайт" in value:
        return "underwriting"
    if "расч" in value:
        return "calculating"
    return "draft"


def _deal_comment(values: dict[str, Any]) -> str | None:
    parts = []
    if values.get("deal_id"):
        parts.append("ID сделки: " + values["deal_id"])
    if values.get("stage"):
        parts.append("Этап: " + values["stage"])
    if values.get("description"):
        parts.append(values["description"])
    if values.get("failure_reason"):
        parts.append("Причина провала: " + values["failure_reason"])
    return "\n".join(parts) or None


def _create_deal_request(session: Session, client_id: UUID, values: dict[str, Any]) -> None:
    closed_at = (
        datetime.combine(values["close_date"], datetime.min.time(), tzinfo=UTC)
        if values.get("close_date")
        else None
    )
    session.add(
        InsuranceRequest(
            id=uuid4(),
            client_id=client_id,
            insurance_type=_deal_insurance_type(values),
            status=_deal_status(values.get("stage")),
            source="deal",
            title=values["title"],
            start_date=values.get("close_date"),
            end_date=None,
            comment=_deal_comment(values),
            deal_amount=_parse_money(values.get("amount")),
            closed_at=closed_at,
        )
    )
    session.commit()


def preview_import(
    session: Session | None, kind: str, table: ParsedTable, mapping: dict[str, str], options: dict[str, Any]
) -> dict[str, Any]:
    lookups = build_lookups(session) if session is not None else Lookups()
    duplicate_mode = options.get("duplicate_mode", "skip")
    match_by = options.get("match_by", "auto")
    tasks: set[tuple[str, str, str]] = set()
    if kind == "tasks" and session is not None:
        for task in session.scalars(select(Task)).all():
            tasks.add((task.title.lower(), str(task.client_id or ""), task.due_date.isoformat()))
    deals: set[tuple[str, str]] = set()
    if kind == "deals" and session is not None:
        for request in session.scalars(select(InsuranceRequest)).all():
            deals.add((request.title.lower(), str(request.client_id or "")))
    rows: list[dict[str, Any]] = []
    counts = {"create": 0, "update": 0, "skip": 0, "error": 0}
    for index, row in enumerate(table.rows, 2):
        if kind == "clients":
            values, errors = _client_values(row, table.headers, mapping)
            duplicate = _find_duplicate(values, lookups, match_by)
            if errors:
                action, message = "error", "; ".join(errors)
            elif duplicate:
                action = "skip" if duplicate_mode == "skip" else "update"
                message = "уже есть в базе" if action == "skip" else "обновит существующего клиента"
            else:
                action, message = "create", "новый клиент"
            if action == "create":
                # Make later rows in the same file see this one as a duplicate.
                temp = Client(
                    id=uuid4(), last_name=values["last_name"], first_name=values["first_name"],
                    birth_date=values["birth_date"], passport_series=values["passport_series"],
                    passport_number=values["passport_number"], client_type="person",
                )
                temp.contacts = []
                if values.get("phone"):
                    temp.contacts.append(ClientContact(contact_type="phone", value=values["phone"]))
                if values.get("email"):
                    temp.contacts.append(ClientContact(contact_type="email", value=values["email"]))
                lookups.add(temp)
            preview_values = {key: (value.isoformat() if isinstance(value, date) else value) for key, value in values.items()}
        elif kind == "tasks":
            values, errors = _task_values(row, table.headers, mapping, options)
            client_id = _task_client(values, lookups)
            duplicate = (values["title"].lower(), str(client_id or ""), values["due_date"].isoformat()) in tasks
            if errors:
                action, message = "error", "; ".join(errors)
            elif not client_id and not options.get("allow_without_client"):
                action, message = "skip", "клиент не найден в базе"
            elif duplicate:
                action, message = "skip", "такая задача уже есть"
            else:
                action, message = "create", "новая задача" + (" (без клиента)" if not client_id else "")
            if action == "create":
                tasks.add((values["title"].lower(), str(client_id or ""), values["due_date"].isoformat()))
            preview_values = {key: (value.isoformat() if isinstance(value, date) else value) for key, value in values.items()}
        else:
            values, errors = _deal_values(row, table.headers, mapping)
            client_id = _client_by_contact(values, lookups)
            key = (values["title"].lower(), str(client_id or ""))
            duplicate = key in deals
            if errors:
                action, message = "error", "; ".join(errors)
            elif not client_id:
                action, message = "skip", "клиент не найден в базе"
            elif duplicate:
                action, message = "skip", "такая сделка уже есть"
            else:
                action, message = "create", "новая сделка"
            if action == "create":
                deals.add(key)
            preview_values = {key: (value.isoformat() if isinstance(value, date) else value) for key, value in values.items()}
        counts[action] += 1
        if len(rows) < 10:
            rows.append({"row": index, "action": action, "message": message, "values": preview_values})
    return {"rows": rows, "counts": counts, "total": len(table.rows)}


def _client_payload(values: dict[str, Any]) -> ClientCreate:
    contacts: list[ClientContactCreate] = []
    if values.get("phone"):
        contacts.append(ClientContactCreate(contact_type="phone", value=values["phone"], purpose="insurance", is_primary=True))
    if values.get("email"):
        contacts.append(ClientContactCreate(contact_type="email", value=values["email"], purpose="insurance", is_primary=True))
    return ClientCreate(
        client_type="organization" if values.get("organization_name") else "person",
        last_name=values.get("last_name"), first_name=values.get("first_name"),
        middle_name=values.get("middle_name"), birth_date=values.get("birth_date"),
        passport_series=values.get("passport_series"), passport_number=values.get("passport_number"),
        passport_issue_date=values.get("passport_issue_date"),
        passport_issued_by=values.get("passport_issued_by"),
        organization_name=values.get("organization_name"), comment=values.get("comment"),
        contacts=contacts,
    )


def _merge_client(session: Session, client_id: UUID, values: dict[str, Any]) -> None:
    client = get_client(session, client_id)
    if client is None:
        return
    contact_rows = [
        ClientContactCreate(contact_type=item.contact_type, value=item.value, purpose=item.purpose, is_primary=item.is_primary)
        for item in client.contacts
    ]
    existing_phones = {normalize_phone(item.value) for item in client.contacts if item.contact_type == "phone"}
    existing_emails = {(item.value or "").lower() for item in client.contacts if item.contact_type == "email"}
    if values.get("phone") and values["phone"] not in existing_phones:
        contact_rows.append(ClientContactCreate(contact_type="phone", value=values["phone"], purpose="insurance", is_primary=True))
    if values.get("email") and values["email"] not in existing_emails:
        contact_rows.append(ClientContactCreate(contact_type="email", value=values["email"], purpose="insurance", is_primary=True))
    data = ClientUpdate(
        client_type=client.client_type,
        last_name=values.get("last_name") or client.last_name,
        first_name=values.get("first_name") or client.first_name,
        middle_name=values.get("middle_name") or client.middle_name,
        birth_date=values.get("birth_date") or client.birth_date,
        passport_series=values.get("passport_series") or client.passport_series,
        passport_number=values.get("passport_number") or client.passport_number,
        passport_issue_date=values.get("passport_issue_date") or client.passport_issue_date,
        passport_issued_by=values.get("passport_issued_by") or client.passport_issued_by,
        organization_name=values.get("organization_name") or client.organization_name,
        comment=values.get("comment") or client.comment,
        gender=client.gender,
        passport_department_code=client.passport_department_code,
        is_nonresident=client.is_nonresident,
        tax_id=client.tax_id,
        contacts=contact_rows,
    )
    update_client(session, client_id, data)
    _save_import_address(session, client_id, values.get("address"))


def _save_import_address(session: Session, client_id: UUID, address: str | None) -> None:
    """Add a current address from the import unless the client already has exactly that one."""
    if not address:
        return
    current = next(
        (item for item in list_client_addresses(session, client_id) if item.is_current), None
    )
    if current is not None and (current.full_address or "").strip() == address:
        return
    create_client_address(
        session, client_id, ClientAddressCreate(full_address=address, source="manual")
    )


def run_import(
    session: Session, kind: str, table: ParsedTable, mapping: dict[str, str], options: dict[str, Any]
) -> dict[str, Any]:
    lookups = build_lookups(session)
    duplicate_mode = options.get("duplicate_mode", "skip")
    match_by = options.get("match_by", "auto")
    created = updated = skipped = 0
    errors: list[dict[str, Any]] = []
    existing_tasks = {
        (task.title.lower(), str(task.client_id or ""), task.due_date.isoformat())
        for task in session.scalars(select(Task)).all()
    }
    existing_deals = {
        (request.title.lower(), str(request.client_id or ""))
        for request in session.scalars(select(InsuranceRequest)).all()
    } if kind == "deals" else set()
    for index, row in enumerate(table.rows, 2):
        if kind == "clients":
            values, row_errors = _client_values(row, table.headers, mapping)
            if row_errors:
                errors.append({"row": index, "message": "; ".join(row_errors)})
                continue
            duplicate = _find_duplicate(values, lookups, match_by)
            if duplicate:
                if duplicate_mode == "update":
                    _merge_client(session, duplicate, values)
                    updated += 1
                else:
                    skipped += 1
                continue
            try:
                client = create_client(session, _client_payload(values))
            except ValueError as error:
                errors.append({"row": index, "message": str(error)})
                continue
            _save_import_address(session, client.id, values.get("address"))
            lookups.add(client)
            created += 1
        elif kind == "tasks":
            values, row_errors = _task_values(row, table.headers, mapping, options)
            if row_errors:
                errors.append({"row": index, "message": "; ".join(row_errors)})
                continue
            client_id = _task_client(values, lookups)
            if not client_id and not options.get("allow_without_client"):
                skipped += 1
                continue
            key = (values["title"].lower(), str(client_id or ""), values["due_date"].isoformat())
            if key in existing_tasks:
                skipped += 1
                continue
            try:
                create_task(
                    session,
                    TaskCreate(
                        client_id=client_id, title=values["title"], description=values["description"],
                        task_type=values["task_type"], start_date=values["start_date"], due_date=values["due_date"],
                    ),
                )
            except ValueError as error:
                errors.append({"row": index, "message": str(error)})
                continue
            existing_tasks.add(key)
            created += 1
        else:
            values, row_errors = _deal_values(row, table.headers, mapping)
            if row_errors:
                errors.append({"row": index, "message": "; ".join(row_errors)})
                continue
            client_id = _client_by_contact(values, lookups)
            if not client_id:
                skipped += 1
                continue
            key = (values["title"].lower(), str(client_id))
            if key in existing_deals:
                skipped += 1
                continue
            try:
                _create_deal_request(session, client_id, values)
            except ValueError as error:
                errors.append({"row": index, "message": str(error)})
                continue
            existing_deals.add(key)
            created += 1
    return {"total": len(table.rows), "created": created, "updated": updated, "skipped": skipped, "errors": errors}


def save_upload(filename: str, data: bytes, kind: str, delimiter: str, encoding: str) -> str:
    IMPORT_DIR.mkdir(parents=True, exist_ok=True)
    token = str(uuid4())
    (IMPORT_DIR / f"{token}.bin").write_bytes(data)
    (IMPORT_DIR / f"{token}.json").write_text(
        json.dumps({
            "filename": filename, "kind": kind, "delimiter": delimiter, "encoding": encoding,
        }, ensure_ascii=False),
        encoding="utf-8",
    )
    cleanup_imports()
    return token


def load_upload(token: str) -> tuple[dict[str, Any], bytes] | None:
    if not re.fullmatch(r"[0-9a-f-]{36}", token):
        return None
    meta_path = IMPORT_DIR / f"{token}.json"
    data_path = IMPORT_DIR / f"{token}.bin"
    if not meta_path.exists() or not data_path.exists():
        return None
    return json.loads(meta_path.read_text(encoding="utf-8")), data_path.read_bytes()


def cleanup_imports(max_age_hours: int = 24) -> None:
    if not IMPORT_DIR.exists():
        return
    cutoff = datetime.now().timestamp() - max_age_hours * 3600
    for path in IMPORT_DIR.iterdir():
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue
