"""The «Документы» page: every client document in one filterable list, with its scan.

Documents are created in the client card. This page is the overview: find a document by type, client or
car, open the client card, download the scan where one was attached.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Client, ClientDocument, ClientDocumentFile, Vehicle

DOCUMENT_TYPE_LABELS = {
    "passport": "Паспорт",
    "vehicle_registration_certificate": "СТС",
    "vehicle_passport": "ПТС",
    "electronic_vehicle_passport": "ЭПТС",
    "insurance_policy": "Страховой полис",
    "mortgage_document": "Документ по ипотеке",
    "credit_agreement": "Кредитный договор",
    "egrn_extract": "Выписка ЕГРН",
    "other": "Другой документ",
}
VEHICLE_DOCUMENT_TYPES = (
    "vehicle_registration_certificate",
    "vehicle_passport",
    "electronic_vehicle_passport",
)
DEFAULT_LIMIT = 500


@dataclass(frozen=True)
class DocumentFilter:
    client: str = ""
    vehicle: str = ""
    document_type: str = ""
    current_only: bool = False

    @classmethod
    def from_query(
        cls,
        client: str = "",
        vehicle: str = "",
        document_type: str = "",
        current: str = "",
    ) -> DocumentFilter:
        return cls(
            client=" ".join(client.split())[:120],
            vehicle=" ".join(vehicle.split())[:120],
            document_type=(
                document_type if document_type in DOCUMENT_TYPE_LABELS else ""
            ),
            current_only=current in {"1", "on", "true", "yes"},
        )


@dataclass(frozen=True)
class DocumentRow:
    id: Any
    client_id: Any
    client_name: str
    document_type: str
    title: str
    series: str | None
    number: str | None
    department_code: str | None
    issued_by: str | None
    issue_date: date | None
    expiry_date: date | None
    is_current: bool
    vehicle_name: str | None
    file_name: str | None
    file_size: int | None
    created_at: Any

    @property
    def type_label(self) -> str:
        return DOCUMENT_TYPE_LABELS.get(self.document_type, self.document_type)

    @property
    def client_url(self) -> str:
        return f"/clients?open={self.client_id}"

    @property
    def scan_url(self) -> str | None:
        if not self.file_name:
            return None
        return f"/api/clients/{self.client_id}/documents/{self.id}/file"

    @property
    def size_text(self) -> str:
        return format_size(self.file_size)

    @property
    def number_text(self) -> str | None:
        parts = []
        if self.series:
            parts.append(f"серия {self.series}")
        if self.number:
            parts.append(f"№ {self.number}")
        return ", ".join(parts) or None


@dataclass
class DocumentDirectory:
    rows: list[DocumentRow]
    types: list[tuple[str, str]]
    filter: DocumentFilter
    total: int = 0
    current_count: int = 0
    scan_count: int = 0
    limited: bool = False


def format_size(size: int | None) -> str:
    if size is None:
        return ""
    if size < 1024:
        return f"{size} Б"
    if size < 1024 * 1024:
        return f"{size / 1024:.1f}".replace(".", ",") + " КБ"
    return f"{size / (1024 * 1024):.1f}".replace(".", ",") + " МБ"


def _client_name(
    client_type: str | None,
    organization_name: str | None,
    last: str | None,
    first: str | None,
    middle: str | None,
) -> str:
    if client_type == "organization" and organization_name:
        return organization_name
    return " ".join(part for part in (last, first, middle) if part).strip() or "Без имени"


def _vehicle_name(make: str | None, model: str | None, plate: str | None) -> str | None:
    parts = [part for part in (make, model) if part]
    if plate:
        parts.append(plate)
    return " ".join(parts) or None


def _conditions(filters: DocumentFilter) -> list[Any]:
    conditions: list[Any] = []
    if filters.client:
        client_name = func.concat_ws(
            " ",
            Client.organization_name,
            Client.last_name,
            Client.first_name,
            Client.middle_name,
        )
        conditions.append(client_name.ilike(f"%{filters.client}%"))
    if filters.vehicle:
        vehicle_text = func.concat_ws(
            " ", Vehicle.make, Vehicle.model, Vehicle.registration_number, Vehicle.vin
        )
        conditions.append(vehicle_text.ilike(f"%{filters.vehicle}%"))
    if filters.document_type:
        conditions.append(ClientDocument.document_type == filters.document_type)
    if filters.current_only:
        conditions.append(ClientDocument.is_current.is_(True))
    return conditions


def _select_columns():
    return (
        ClientDocument.id,
        ClientDocument.client_id,
        Client.last_name,
        Client.first_name,
        Client.middle_name,
        Client.client_type,
        Client.organization_name,
        ClientDocument.document_type,
        ClientDocument.title,
        ClientDocument.series,
        ClientDocument.number,
        ClientDocument.department_code,
        ClientDocument.issued_by,
        ClientDocument.issue_date,
        ClientDocument.expiry_date,
        ClientDocument.is_current,
        Vehicle.make,
        Vehicle.model,
        Vehicle.registration_number,
        ClientDocumentFile.file_name,
        ClientDocumentFile.size_bytes,
        ClientDocument.created_at,
    )


def list_documents(
    session: Session,
    filters: DocumentFilter | None = None,
    *,
    limit: int = DEFAULT_LIMIT,
) -> list[DocumentRow]:
    filters = filters or DocumentFilter()
    statement = (
        select(*_select_columns())
        .join(Client, Client.id == ClientDocument.client_id)
        .outerjoin(Vehicle, Vehicle.id == ClientDocument.vehicle_id)
        .outerjoin(ClientDocumentFile, ClientDocumentFile.document_id == ClientDocument.id)
        .where(*_conditions(filters))
        .order_by(ClientDocument.is_current.desc(), ClientDocument.created_at.desc())
        .limit(limit)
    )
    return [
        DocumentRow(
            id=row["id"],
            client_id=row["client_id"],
            client_name=_client_name(
                row["client_type"],
                row["organization_name"],
                row["last_name"],
                row["first_name"],
                row["middle_name"],
            ),
            document_type=row["document_type"],
            title=row["title"],
            series=row["series"],
            number=row["number"],
            department_code=row["department_code"],
            issued_by=row["issued_by"],
            issue_date=row["issue_date"],
            expiry_date=row["expiry_date"],
            is_current=bool(row["is_current"]),
            vehicle_name=_vehicle_name(row["make"], row["model"], row["registration_number"]),
            file_name=row["file_name"],
            file_size=row["size_bytes"],
            created_at=row["created_at"],
        )
        for row in session.execute(statement).mappings().all()
    ]


def list_document_types(session: Session) -> list[tuple[str, str]]:
    present = session.scalars(
        select(ClientDocument.document_type)
        .distinct()
        .order_by(ClientDocument.document_type)
    ).all()
    return [
        (value, DOCUMENT_TYPE_LABELS.get(value, value))
        for value in present
        if value in DOCUMENT_TYPE_LABELS
    ]


def document_directory(
    session: Session,
    filters: DocumentFilter | None = None,
    *,
    limit: int = DEFAULT_LIMIT,
) -> DocumentDirectory:
    filters = filters or DocumentFilter()
    rows = list_documents(session, filters, limit=limit)
    return DocumentDirectory(
        rows=rows,
        types=list_document_types(session),
        filter=filters,
        total=len(rows),
        current_count=sum(1 for row in rows if row.is_current),
        scan_count=sum(1 for row in rows if row.file_name),
        limited=len(rows) >= limit,
    )
