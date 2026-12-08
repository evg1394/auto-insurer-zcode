"""The «Полисы» and «Документы» pages: real lists with filters instead of the old placeholder links."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from auto_insurer import api, web
from auto_insurer.services.document_directory import (
    DocumentDirectory,
    DocumentFilter,
    DocumentRow,
    document_directory,
    format_size,
)
from auto_insurer.services.policy_directory import (
    PolicyDirectory,
    PolicyFilter,
    PolicyRow,
    policy_directory,
)

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
TEMPLATES = WEB / "templates"


class _Result:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows

    def mappings(self):
        return self


class _CapturingSession:
    """Records compiled SQL and replays prepared rows: one entry per execute()/scalars() call."""

    def __init__(self, results=(), scalar_rows=()):
        self._results = list(results)
        self._scalar_rows = list(scalar_rows)
        self.sql = []

    def _compile(self, statement):
        self.sql.append(str(statement.compile(dialect=postgresql.dialect())))

    def execute(self, statement):
        self._compile(statement)
        return _Result(self._results.pop(0))

    def scalars(self, statement):
        self._compile(statement)
        return _Result(self._scalar_rows.pop(0))


def _policy_db_row(**overrides):
    """A row as `.mappings()` returns it, with the client name split back into columns."""
    row = _policy_row()
    row.pop("client_name")
    row.pop("vehicle_name")
    row.pop("days_left")
    row.update(
        last_name="Иванов", first_name="Иван", middle_name="Петрович",
        client_type="person", organization_name=None,
        make="Toyota", model="Camry", registration_number="А123ВС777",
    )
    row.update(overrides)
    return row


def _policy_row(**overrides):
    values = {
        "id": uuid4(),
        "client_id": uuid4(),
        "request_id": uuid4(),
        "client_name": "Иванов Иван Петрович",
        "request_title": "ОСАГО Toyota",
        "insurer_name": "Росгосстрах",
        "product_name": "ОСАГО",
        "policy_number": "XXX 0123456789",
        "status": "issued",
        "payment_status": "paid",
        "premium_amount": Decimal("8450.50"),
        "commission_amount": Decimal("1690.10"),
        "start_date": date(2026, 11, 1),
        "end_date": date(2027, 10, 31),
        "issued_at": date(2026, 11, 1),
        "vehicle_name": "Toyota Camry А123ВС777",
        "days_left": 347,
    }
    values.update(overrides)
    return values


def test_policy_filter_ignores_unknown_select_values_and_parses_date():
    filters = PolicyFilter.from_query(
        q="  Иванов   Иван ", insurer="Росгосстрах", status="unknown", payment="paid",
        expiry="soon", end_before="2027-01-31",
    )
    assert filters.q == "Иванов Иван"
    assert filters.status == ""
    assert filters.payment == "paid"
    assert filters.expiry == "all"
    assert filters.end_before == date(2027, 1, 31)
    assert PolicyFilter.from_query(end_before="31.01.2027").end_before is None


def test_policy_row_formats_labels_days_and_links():
    row = PolicyRow(**_policy_row(status="active", days_left=12, payment_status="partial"))
    assert row.status_label == "Действует"
    assert row.payment_label == "Частично"
    assert row.is_active_now and row.is_expiring
    assert row.days_text == "осталось 12 дн."
    assert row.premium_text == "8 450,50"
    assert row.commission_text == "1 690,10"
    assert row.client_url == f"/clients?open={row.client_id}"
    assert row.request_url == f"/requests/{row.request_id}"


def test_policy_row_without_request_or_number_is_safe():
    row = PolicyRow(**_policy_row(request_id=None, policy_number=None, status="cancelled"))
    assert row.request_url is None
    assert row.days_text == "аннулирован"
    assert row.policy_number is None


def test_policy_query_joins_reference_tables_and_applies_every_filter():
    session = _CapturingSession(
        results=[[]],
        scalar_rows=[["Росгосстрах", "Согласие"]],
    )
    directory = policy_directory(
        session,
        PolicyFilter(
            q="иванов", insurer="Росгосстрах", status="active", payment="paid",
            expiry="expiring", end_before=date(2027, 1, 31),
        ),
        today=date(2026, 11, 18),
    )
    assert directory.rows == []
    assert directory.insurers == ["Росгосстрах", "Согласие"]
    sql = session.sql[0]
    assert "JOIN clients" in sql
    assert "LEFT OUTER JOIN requests" in sql
    assert "LEFT OUTER JOIN vehicles" in sql
    assert "issued_policies.status =" in sql
    assert "issued_policies.payment_status =" in sql
    assert "issued_policies.insurer_name =" in sql
    assert "issued_policies.end_date <=" in sql
    assert "issued_policies.end_date >=" in sql
    assert "replace(issued_policies.policy_number" in sql


def test_policy_directory_counts_and_money_come_from_the_filtered_rows():
    rows = [
        _policy_db_row(status="active", end_date=date(2026, 11, 28),
                       premium_amount=Decimal(1000)),
        _policy_db_row(status="active", end_date=date(2027, 3, 1),
                       premium_amount=Decimal(2000), commission_amount=None),
        _policy_db_row(status="expired", end_date=date(2026, 11, 1),
                       premium_amount=Decimal(3000), commission_amount=Decimal(300)),
    ]
    session = _CapturingSession(results=[rows], scalar_rows=[["Росгосстрах"]])
    directory = policy_directory(session, today=date(2026, 11, 18))
    assert directory.total == 3
    assert directory.active_count == 2
    assert directory.expiring_count == 1
    assert directory.premium_text == "6 000,00"
    assert directory.commission_text == "1 990,10"
    assert directory.limited is False


def test_organization_policies_show_the_company_name_not_bez_imeni():
    row = _policy_db_row(
        client_type="organization", organization_name="ООО «Ромашка»",
        last_name=None, first_name=None, middle_name=None,
    )
    session = _CapturingSession(results=[[row]], scalar_rows=[[]])
    directory = policy_directory(session, today=date(2026, 11, 18))
    assert directory.rows[0].client_name == "ООО «Ромашка»"
    assert "clients.organization_name" in session.sql[0]


def test_document_filter_reads_checkbox_and_rejects_unknown_type():
    filters = DocumentFilter.from_query(
        client=" Иванов ", vehicle=" Camry ", document_type="insurance_policy", current="1"
    )
    assert filters.client == "Иванов"
    assert filters.vehicle == "Camry"
    assert filters.document_type == "insurance_policy"
    assert filters.current_only is True
    assert DocumentFilter.from_query(document_type="no-such-type").document_type == ""


def test_document_row_maps_type_scan_size_and_links():
    row = DocumentRow(
        id=uuid4(), client_id=uuid4(), client_name="Иванов Иван", document_type="insurance_policy",
        title="Страховой полис ОСАГО", series="XXX", number="0123456789", department_code="770-001",
        issued_by="ОВД", issue_date=date(2015, 6, 1), expiry_date=None, is_current=True,
        vehicle_name=None, file_name="полис.pdf", file_size=2048, created_at=None,
    )
    assert row.type_label == "Страховой полис"
    assert row.number_text == "серия XXX, № 0123456789"
    assert row.scan_url.endswith(f"/api/clients/{row.client_id}/documents/{row.id}/file")
    assert row.size_text == "2,0 КБ"
    assert row.client_url == f"/clients?open={row.client_id}"
    assert format_size(68) == "68 Б"
    assert format_size(None) == ""


def test_document_without_scan_has_no_download_link():
    row = DocumentRow(
        id=uuid4(), client_id=uuid4(), client_name="Петрова Мария", document_type="other",
        title="Договор", series=None, number=None, department_code=None, issued_by=None,
        issue_date=None, expiry_date=None, is_current=False, vehicle_name=None,
        file_name=None, file_size=None, created_at=None,
    )
    assert row.scan_url is None
    assert row.number_text is None
    assert row.type_label == "Другой документ"


def test_document_query_joins_scans_and_applies_filters():
    session = _CapturingSession(results=[[]], scalar_rows=[["insurance_policy", "other"]])
    directory = document_directory(
        session,
        DocumentFilter(client="иванов", vehicle="camry", document_type="insurance_policy",
                       current_only=True),
    )
    assert directory.rows == []
    assert directory.types == [("insurance_policy", "Страховой полис"), ("other", "Другой документ")]
    sql = session.sql[0]
    assert "JOIN clients" in sql
    assert "LEFT OUTER JOIN vehicles" in sql
    assert "LEFT OUTER JOIN client_document_files" in sql
    assert "client_documents.document_type =" in sql
    assert "client_documents.is_current IS true" in sql


def test_document_directory_counts_scans_and_current_rows():
    base = {
        "last_name": "Иванов", "first_name": "Иван", "middle_name": "Петрович",
        "client_type": "person", "organization_name": None,
        "department_code": None, "issued_by": None, "issue_date": None, "expiry_date": None,
        "make": None, "model": None, "registration_number": None, "created_at": None,
    }
    rows = [
        dict(id=uuid4(), client_id=uuid4(), document_type="insurance_policy",
             title="Полис", series=None, number=None, is_current=True, file_name="a.pdf",
             size_bytes=10, **base),
        dict(id=uuid4(), client_id=uuid4(), document_type="other",
             title="Договор", series=None, number=None, is_current=False, file_name=None,
             size_bytes=None, **base),
    ]
    session = _CapturingSession(results=[rows], scalar_rows=[["insurance_policy", "other"]])
    directory = document_directory(session)
    assert directory.total == 2
    assert directory.current_count == 1
    assert directory.scan_count == 1


def _policy_directory_payload():
    row = PolicyRow(**_policy_row())
    return PolicyDirectory(
        rows=[row], insurers=["Росгосстрах"], filter=PolicyFilter(),
        total=1, active_count=1, expiring_count=0,
        premium_text="8 450,50", commission_text="1 690,10",
    )


def _document_directory_payload():
    row = DocumentRow(
        id=uuid4(), client_id=uuid4(), client_name="Иванов Иван", document_type="insurance_policy",
        title="Страховой полис ОСАГО", series="XXX", number="0123456789", department_code=None,
        issued_by=None, issue_date=date(2015, 6, 1), expiry_date=None, is_current=True,
        vehicle_name=None, file_name="полис.pdf", file_size=2048, created_at=None,
    )
    return DocumentDirectory(
        rows=[row], types=[("insurance_policy", "Страховой полис")], filter=DocumentFilter(),
        total=1, current_count=1, scan_count=1,
    )


def test_policies_page_renders_rows_filters_and_links(monkeypatch):
    monkeypatch.setattr(web, "policy_directory", lambda session, filters: _policy_directory_payload())
    response = TestClient(api.app).get("/policies?status=issued")
    assert response.status_code == 200
    body = response.text
    assert "Полисы" in body and "XXX 0123456789" in body
    assert "Росгосстрах" in body and "Иванов Иван Петрович" in body
    assert "8 450,50" in body and "1 690,10" in body
    assert 'href="/policies"' in body and 'action="/policies"' in body
    assert 'value="issued" selected' in body
    assert 'class="nav-item active" href="/policies"' in body


def test_documents_page_renders_rows_scans_and_links(monkeypatch):
    monkeypatch.setattr(
        web, "document_directory", lambda session, filters: _document_directory_payload()
    )
    response = TestClient(api.app).get("/documents?document_type=insurance_policy")
    assert response.status_code == 200
    body = response.text
    assert "Страховой полис ОСАГО" in body and "Иванов Иван" in body
    assert "полис.pdf" in body and "2,0 КБ" in body
    assert "/documents/" in body and "/file" in body
    assert 'action="/documents"' in body
    assert 'class="nav-item active" href="/documents"' in body


def test_document_page_says_when_there_is_no_scan(monkeypatch):
    payload = _document_directory_payload()
    row = payload.rows[0]
    payload.rows = [DocumentRow(
        id=row.id, client_id=row.client_id, client_name=row.client_name,
        document_type=row.document_type, title=row.title, series=row.series,
        number=row.number, department_code=row.department_code, issued_by=row.issued_by,
        issue_date=row.issue_date, expiry_date=row.expiry_date, is_current=row.is_current,
        vehicle_name=row.vehicle_name, file_name=None, file_size=None, created_at=None,
    )]
    payload.scan_count = 0
    monkeypatch.setattr(web, "document_directory", lambda session, filters: payload)
    body = TestClient(api.app).get("/documents").text
    assert "Нет скана" in body


def test_every_page_links_to_the_real_policies_and_documents_pages():
    for template in sorted(TEMPLATES.glob("*.html")):
        if template.name == "request_modal.html" or template.name.startswith("print_"):
            continue
        page = template.read_text(encoding="utf-8")
        assert 'href="/policies"' in page, f"{template.name} has no policies link"
        assert 'href="/documents"' in page, f"{template.name} has no documents link"
        assert 'href="#policies"' not in page and 'href="#documents"' not in page


def test_directory_pages_have_no_external_scripts_and_use_current_assets():
    for name in ("policies.html", "documents.html"):
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "http://" not in page and "https://" not in page
        assert "app.css') }}?v=20261207-14" in page
        assert "/theme.js" in page and "/shutdown.js" in page
        assert "??" not in page
