"""Export of the client base: CSV, XLSX and the import round-trip."""
import io
import zipfile
from datetime import date, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services.clients_export import (
    EXPORT_HEADER,
    build_clients_csv,
    build_clients_xlsx,
    export_file_name,
)
from auto_insurer.services.imports import parse_xlsx, suggest_mapping


def _rows():
    return [
        {
            "last_name": "Иванов", "first_name": "Иван", "middle_name": "Петрович",
            "organization_name": None, "birth_date": date(1990, 5, 17),
            "phone": "+7 999 000-00-00", "email": "ivanov@example.com",
            "passport_series": "4512", "passport_number": "345678",
            "passport_issue_date": date(2015, 6, 1), "passport_issued_by": "ОВД Тверского района",
            "comment": "Клиент с 2024 года", "client_type": "Физическое лицо",
            "address": "Тверь, Советская, 1", "created_at": datetime(2026, 11, 10, 12),
        },
        {
            "last_name": None, "first_name": None, "middle_name": None,
            "organization_name": "ООО «Ромашка»", "birth_date": None,
            "phone": "+7 999 111-22-33", "email": None,
            "passport_series": None, "passport_number": None,
            "passport_issue_date": None, "passport_issued_by": None,
            "comment": "=Проверка формулы", "client_type": "Юридическое лицо",
            "address": None, "created_at": datetime(2026, 11, 11, 9),
        },
    ]


def test_csv_is_excel_friendly_and_import_compatible():
    text = build_clients_csv(_rows())
    assert text.startswith("\ufeff")
    lines = text.split("\r\n")
    assert lines[0] == "\ufeff" + ";".join(EXPORT_HEADER)
    assert "Иванов;Иван;Петрович" in lines[1]
    assert "17.05.1990" in lines[1] and "01.06.2015" in lines[1]
    assert "ООО «Ромашка»" in lines[2]
    assert "'=Проверка формулы" in lines[2]  # Excel does not run it as a formula


def test_csv_headers_are_recognised_by_the_importer():
    mapping = suggest_mapping(EXPORT_HEADER, "clients")
    for field in ("last_name", "first_name", "middle_name", "organization_name",
                  "birth_date", "phone", "email", "passport_series", "passport_number",
                  "passport_issue_date", "passport_issued_by", "comment"):
        assert field in mapping, field


def test_xlsx_is_a_real_workbook_with_the_same_rows():
    data = build_clients_xlsx(_rows())
    archive = zipfile.ZipFile(io.BytesIO(data))
    names = set(archive.namelist())
    for part in ("[Content_Types].xml", "xl/workbook.xml", "xl/worksheets/sheet1.xml", "xl/styles.xml"):
        assert part in names, part
    sheet = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
    assert 't="inlineStr"' in sheet and "Иванов" in sheet

    parsed = parse_xlsx(data)
    assert parsed.headers == EXPORT_HEADER
    assert len(parsed.rows) == 2
    assert parsed.rows[0][:3] == ["Иванов", "Иван", "Петрович"]
    assert parsed.rows[1][3] == "ООО «Ромашка»"


def test_export_file_name_is_dated():
    assert export_file_name("csv", date(2026, 11, 19)) == "clients-2026-11-19.csv"
    assert export_file_name("xlsx", date(2026, 11, 19)) == "clients-2026-11-19.xlsx"


def test_csv_endpoint_returns_a_download(monkeypatch):
    monkeypatch.setattr(api, "collect_client_rows", lambda session: _rows())
    response = TestClient(api.app).get("/api/export/clients.csv")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert "clients-" in response.headers["content-disposition"]
    assert "Иванов" in response.text


def test_xlsx_endpoint_returns_a_workbook(monkeypatch):
    monkeypatch.setattr(api, "collect_client_rows", lambda session: _rows())
    response = TestClient(api.app).get("/api/export/clients.xlsx")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert "attachment" in response.headers["content-disposition"]
    assert response.content[:2] == b"PK"


def test_data_page_offers_both_exports():
    page = (
        Path(__file__).resolve().parents[1]
        / "src/auto_insurer/web/templates/data.html"
    ).read_text(encoding="utf-8")
    assert "/api/export/clients.csv" in page and "/api/export/clients.xlsx" in page
    assert "Экспорт клиентов" in page
