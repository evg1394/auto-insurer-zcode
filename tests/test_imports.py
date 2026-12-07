"""Import clients and tasks from CSV/XLSX with configurable columns."""
import io
import zipfile
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.services import imports

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _xlsx(rows: list[list[str]]) -> bytes:
    sheet_rows = []
    for row_index, row in enumerate(rows, 1):
        cells = []
        for column_index, value in enumerate(row):
            letter = chr(65 + column_index)
            cells.append(
                f'<c r="{letter}{row_index}" t="inlineStr"><is><t>{value}</t></is></c>'
            )
        sheet_rows.append(f'<row r="{row_index}">{"".join(cells)}</row>')
    sheet = (
        '<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="http://schemas.openxmlformats.org/'
        'spreadsheetml/2006/main"><sheetData>' + "".join(sheet_rows) + "</sheetData></worksheet>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("xl/worksheets/sheet1.xml", sheet)
    return buffer.getvalue()


def test_csv_parses_headers_and_rows_with_semicolon():
    table = imports.parse_csv("Фамилия;Имя;Телефон\nИванов;Иван;+79991234567\n".encode())
    assert table.headers == ["Фамилия", "Имя", "Телефон"]
    assert table.rows == [["Иванов", "Иван", "+79991234567"]]
    assert table.delimiter == ";"


def test_csv_understands_windows_1251():
    table = imports.parse_csv("Фамилия;Имя\nПетрова;Анна\n".encode("cp1251"), encoding="cp1251")
    assert table.rows == [["Петрова", "Анна"]]
    assert table.encoding == "cp1251"


def test_xlsx_reads_inline_strings():
    table = imports.parse_xlsx(_xlsx([["Фамилия", "Имя"], ["Сидоров", "Пётр"]]))
    assert table.headers == ["Фамилия", "Имя"]
    assert table.rows == [["Сидоров", "Пётр"]]


def test_mapping_recognises_russian_and_english_headers():
    mapping = imports.suggest_mapping(
        ["Фамилия", "Имя", "Телефон", "E-mail", "Дата рождения", "Комментарий"], "clients"
    )
    assert mapping == {
        "last_name": "Фамилия", "first_name": "Имя", "phone": "Телефон",
        "email": "E-mail", "birth_date": "Дата рождения", "comment": "Комментарий",
    }
    task_mapping = imports.suggest_mapping(["Task", "Due date", "Client phone"], "tasks")
    assert task_mapping == {"title": "Task", "due_date": "Due date", "client_phone": "Client phone"}


def test_dates_and_phones_are_normalised():
    assert imports.parse_date("17.05.1990") == date(1990, 5, 17)
    assert imports.parse_date("1990-05-17") == date(1990, 5, 17)
    assert imports.parse_date("30000") == date(1982, 2, 18)
    assert imports.parse_date("не дата") is None
    assert imports.normalize_phone("+7 (999) 123-45-67") == "+79991234567"
    assert imports.normalize_phone("89997654321") == "+79997654321"
    assert imports.normalize_phone("123") is None


def _lookups_with_client(phone: str) -> imports.Lookups:
    lookups = imports.Lookups()
    client = SimpleNamespace(
        id=uuid4(), last_name="Иванов", first_name="Иван", birth_date=date(1990, 5, 17),
        passport_series="4512", passport_number="345678",
        contacts=[SimpleNamespace(contact_type="phone", value=phone)],
    )
    lookups.add(client)
    return lookups


def test_preview_marks_duplicate_and_bad_phone(monkeypatch):
    table = imports.parse_csv(
        "Фамилия;Имя;Телефон\nИванов;Иван;+79991234567\nПетрова;Анна;+79997654321\nСидоров;Пётр;123\n".encode()
    )
    mapping = imports.suggest_mapping(table.headers, "clients")
    lookups = _lookups_with_client("+79991234567")
    monkeypatch.setattr(imports, "build_lookups", lambda session: lookups)
    preview = imports.preview_import(object(), "clients", table, mapping, {"match_by": "phone", "duplicate_mode": "skip"})
    assert preview["counts"] == {"create": 1, "update": 0, "skip": 1, "error": 1}
    assert preview["rows"][0]["action"] == "skip"
    assert preview["rows"][2]["action"] == "error"


class _Scalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self):
        self.scalars = lambda statement: _Scalars([])


def test_run_import_creates_clients(monkeypatch):
    table = imports.parse_csv("Фамилия;Имя;Телефон\nПетрова;Анна;+79997654321\n".encode())
    mapping = imports.suggest_mapping(table.headers, "clients")
    created = []

    def fake_create(session, payload):
        created.append(payload)
        return SimpleNamespace(
            id=uuid4(), last_name=payload.last_name, first_name=payload.first_name,
            birth_date=payload.birth_date, passport_series=None, passport_number=None,
            contacts=[SimpleNamespace(contact_type=item.contact_type, value=item.value) for item in payload.contacts],
        )

    monkeypatch.setattr(imports, "build_lookups", lambda session: imports.Lookups())
    monkeypatch.setattr(imports, "create_client", fake_create)
    result = imports.run_import(FakeSession(), "clients", table, mapping, {"match_by": "auto", "duplicate_mode": "skip"})
    assert result == {"total": 1, "created": 1, "updated": 0, "skipped": 0, "errors": []}
    assert created[0].contacts[0].value == "+79997654321"


def test_address_column_is_mapped_and_stored(monkeypatch):
    table = imports.parse_csv(
        "Фамилия/название;Имя;Адрес\nПетрова;Анна;г. Уфа ул. Ленина д. 1\n".encode()
    )
    mapping = imports.suggest_mapping(table.headers, "clients")
    assert mapping["last_name"] == "Фамилия/название"
    assert mapping["address"] == "Адрес"
    values, errors = imports._client_values(table.rows[0], table.headers, mapping)
    assert errors == [] and values["address"] == "г. Уфа ул. Ленина д. 1"

    def fake_create(session, payload):
        return SimpleNamespace(
            id=uuid4(), last_name="Петрова", first_name="Анна", birth_date=None,
            passport_series=None, passport_number=None, contacts=[],
        )

    addresses = []
    monkeypatch.setattr(imports, "build_lookups", lambda session: imports.Lookups())
    monkeypatch.setattr(imports, "create_client", fake_create)
    monkeypatch.setattr(imports, "list_client_addresses", lambda session, client_id: [])
    monkeypatch.setattr(
        imports, "create_client_address",
        lambda session, client_id, data: addresses.append((client_id, data)),
    )
    result = imports.run_import(FakeSession(), "clients", table, mapping, {"match_by": "auto", "duplicate_mode": "skip"})
    assert result["created"] == 1
    assert len(addresses) == 1 and addresses[0][1].full_address == "г. Уфа ул. Ленина д. 1"


def _run_tasks_import(monkeypatch, text, options=None):
    table = imports.parse_csv(text.encode())
    mapping = imports.suggest_mapping(table.headers, "tasks")
    created = []
    lookups = _lookups_with_client("+79997654321")
    monkeypatch.setattr(imports, "build_lookups", lambda session: lookups)
    monkeypatch.setattr(imports, "create_task", lambda session, payload: created.append(payload))
    result = imports.run_import(
        FakeSession(), "tasks", table, mapping,
        {"match_by": "auto", "allow_without_client": False, "default_due_days": 7, **(options or {})},
    )
    return result, created


def test_run_import_tasks_links_known_client_and_skips_unknown(monkeypatch):
    due = (date.today() + timedelta(days=3)).strftime("%d.%m.%Y")
    result, created = _run_tasks_import(
        monkeypatch, f"Название;Срок;Телефон клиента\nПозвонить;{due};+79997654321\nБез клиента;{due};+79990000000\n"
    )
    assert result["created"] == 1 and result["skipped"] == 1
    assert created[0].title == "Позвонить" and created[0].client_id is not None


def test_run_import_tasks_keeps_overdue_task_as_overdue(monkeypatch):
    overdue = (date.today() - timedelta(days=10)).strftime("%d.%m.%Y")
    result, created = _run_tasks_import(
        monkeypatch, f"Название;Срок;Телефон клиента\nПозвонить;{overdue};+79997654321\n"
    )
    assert result["created"] == 1 and result["errors"] == []
    assert created[0].start_date == created[0].due_date == date.today() - timedelta(days=10)


def test_import_page_and_data_page_link_are_present():
    response = TestClient(api.app).get("/settings/import")
    assert response.status_code == 200
    assert "Импорт из Excel/CSV" in response.text
    assert "import.js" in response.text
    assert 'href="/settings/import"' in (TEMPLATES / "data.html").read_text(encoding="utf-8")
    script = (STATIC / "import.js").read_text(encoding="utf-8")
    assert "/api/imports/preview" in script and "/run" in script
    assert "data-import-field" in script and "data-option" in script


def test_import_api_preview_and_run(monkeypatch, tmp_path):
    monkeypatch.setattr(imports, "IMPORT_DIR", tmp_path)
    monkeypatch.setattr(
        imports, "preview_import",
        lambda session, kind, table, mapping, options: {
            "rows": [], "counts": {"create": 1, "update": 0, "skip": 0, "error": 0}, "total": 1,
        },
    )
    monkeypatch.setattr(
        imports, "run_import",
        lambda session, kind, table, mapping, options: {
            "total": 1, "created": 1, "updated": 0, "skipped": 0, "errors": [],
        },
    )
    api.app.dependency_overrides[get_session] = lambda: None
    try:
        client = TestClient(api.app)
        response = client.post(
            "/api/imports/preview?kind=clients",
            content="Фамилия;Имя\nИванов;Иван\n".encode(),
            headers={"X-File-Name": "clients.csv"},
        )
        assert response.status_code == 200
        payload = response.json()
        assert payload["mapping"] == {"last_name": "Фамилия", "first_name": "Имя"}
        assert payload["preview"]["counts"]["create"] == 1
        run = client.post(
            f"/api/imports/{payload['token']}/run",
            json={"kind": "clients", "mapping": payload["mapping"], "options": {}},
        )
        assert run.status_code == 200
        assert run.json()["result"]["created"] == 1
        assert client.post("/api/imports/not-a-token/run", json={}).status_code in (404, 422)
    finally:
        api.app.dependency_overrides.pop(get_session, None)
