"""Export of the whole client base to a file another CRM or Excel can read.

The CSV column names match the import synonyms, so the file can be imported back into this CRM.
UTF-8 with BOM and «;» make Excel open it with one double click; XLSX is a real Excel workbook built with the
standard library only. Cells starting with = @ + - are prefixed with an apostrophe to stay text.
"""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import date
from typing import Any
from xml.sax.saxutils import escape

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, ClientAddress, ClientContact
from .portfolio_export import _date, _text

EXPORT_HEADER = [
    "Фамилия", "Имя", "Отчество", "Организация", "Дата рождения", "Телефон", "E-mail",
    "Серия паспорта", "Номер паспорта", "Дата выдачи", "Кем выдан", "Комментарий",
    "Тип клиента", "Адрес", "Создан",
]
CLIENT_TYPES = {"person": "Физическое лицо", "organization": "Юридическое лицо"}
COLUMN_WIDTHS = [18, 16, 16, 24, 14, 18, 24, 14, 14, 14, 28, 32, 18, 40, 14]


def _contact_map(session: Session, client_ids: set[Any], contact_type: str) -> dict[Any, str]:
    contacts = session.scalars(
        select(ClientContact)
        .where(ClientContact.contact_type == contact_type, ClientContact.archived_at.is_(None))
        .order_by(ClientContact.is_primary.desc(), ClientContact.created_at)
    ).all()
    result: dict[Any, str] = {}
    for contact in contacts:
        if contact.client_id in client_ids and contact.client_id not in result:
            result[contact.client_id] = contact.value
    return result


def collect_client_rows(session: Session) -> list[dict[str, Any]]:
    clients = session.scalars(select(Client).order_by(Client.last_name, Client.first_name)).all()
    ids = {client.id for client in clients}
    phones = _contact_map(session, ids, "phone")
    emails = _contact_map(session, ids, "email")
    addresses: dict[Any, str] = {}
    for address in session.scalars(
        select(ClientAddress).order_by(ClientAddress.is_current.desc(), ClientAddress.created_at)
    ).all():
        if address.client_id in ids and address.client_id not in addresses:
            addresses[address.client_id] = address.full_address
    rows = []
    for client in clients:
        rows.append({
            "last_name": client.last_name,
            "first_name": client.first_name,
            "middle_name": client.middle_name,
            "organization_name": client.organization_name,
            "birth_date": client.birth_date,
            "phone": phones.get(client.id, ""),
            "email": emails.get(client.id, ""),
            "passport_series": client.passport_series,
            "passport_number": client.passport_number,
            "passport_issue_date": client.passport_issue_date,
            "passport_issued_by": client.passport_issued_by,
            "comment": client.comment,
            "client_type": CLIENT_TYPES.get(client.client_type, client.client_type),
            "address": addresses.get(client.id, ""),
            "created_at": client.created_at,
        })
    return rows


def build_clients_csv(rows: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(EXPORT_HEADER)
    for row in rows:
        writer.writerow([
            _text(row.get("last_name")),
            _text(row.get("first_name")),
            _text(row.get("middle_name")),
            _text(row.get("organization_name")),
            _date(row.get("birth_date")),
            _text(row.get("phone")),
            _text(row.get("email")),
            _text(row.get("passport_series")),
            _text(row.get("passport_number")),
            _date(row.get("passport_issue_date")),
            _text(row.get("passport_issued_by")),
            _text(row.get("comment")),
            _text(row.get("client_type")),
            _text(row.get("address")),
            _date(row.get("created_at")),
        ])
    return "\ufeff" + out.getvalue()


def _column(index: int) -> str:
    letters = ""
    index += 1
    while index:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _sheet_xml(rows: list[dict[str, Any]]) -> str:
    table = [EXPORT_HEADER]
    for row in rows:
        table.append([
            _text(row.get("last_name")),
            _text(row.get("first_name")),
            _text(row.get("middle_name")),
            _text(row.get("organization_name")),
            _date(row.get("birth_date")),
            _text(row.get("phone")),
            _text(row.get("email")),
            _text(row.get("passport_series")),
            _text(row.get("passport_number")),
            _date(row.get("passport_issue_date")),
            _text(row.get("passport_issued_by")),
            _text(row.get("comment")),
            _text(row.get("client_type")),
            _text(row.get("address")),
            _date(row.get("created_at")),
        ])
    columns = "".join(
        f'<col min="{index + 1}" max="{index + 1}" width="{width}" customWidth="1"/>'
        for index, width in enumerate(COLUMN_WIDTHS)
    )
    body = []
    for row_number, values in enumerate(table, start=1):
        cells = "".join(
            f'<c r="{_column(index)}{row_number}" t="inlineStr"><is>'
            f"<t>{escape(value)}</t></is></c>"
            for index, value in enumerate(values)
            if value != ""
        )
        body.append(f'<row r="{row_number}">{cells}</row>')
    return (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{columns}</cols><sheetData>{''.join(body)}</sheetData></worksheet>"
    )


_CONTENT_TYPES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
    '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    '<Override PartName="/xl/workbook.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
    '<Override PartName="/xl/worksheets/sheet1.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
    '<Override PartName="/xl/styles.xml" '
    'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
    "</Types>"
)
_ROOT_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" '
    'Target="xl/workbook.xml"/></Relationships>'
)
_WORKBOOK = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
    'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
    '<sheets><sheet name="Клиенты" sheetId="1" r:id="rId1"/></sheets></workbook>'
)
_WORKBOOK_RELS = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
    '<Relationship Id="rId1" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
    'Target="worksheets/sheet1.xml"/>'
    '<Relationship Id="rId2" '
    'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" '
    'Target="styles.xml"/></Relationships>'
)
_STYLES = (
    '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
    '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
    '<fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="1"><fill><patternFill patternType="none"/></fill></fills>'
    '<borders count="1"><border/></borders>'
    '<cellStyleXfs count="1"><xf/></cellStyleXfs>'
    '<cellXfs count="1"><xf xfId="0"/></cellXfs>'
    "</styleSheet>"
)


def build_clients_xlsx(rows: list[dict[str, Any]]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", _CONTENT_TYPES)
        archive.writestr("_rels/.rels", _ROOT_RELS)
        archive.writestr("xl/workbook.xml", _WORKBOOK)
        archive.writestr("xl/_rels/workbook.xml.rels", _WORKBOOK_RELS)
        archive.writestr("xl/styles.xml", _STYLES)
        archive.writestr("xl/worksheets/sheet1.xml", _sheet_xml(rows))
    return buffer.getvalue()


def export_file_name(extension: str, today: date | None = None) -> str:
    return f"clients-{(today or date.today()):%Y-%m-%d}.{extension}"
