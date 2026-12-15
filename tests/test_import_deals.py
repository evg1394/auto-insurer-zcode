"""Import tasks by contact surname and deals as linked requests."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from auto_insurer.services import imports

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class _Scalars:
    def __init__(self, rows):
        self.rows = rows

    def all(self):
        return self.rows


def test_task_contact_surname_and_datetime_are_parsed(monkeypatch):
    table = imports.parse_csv(
        "Название;Контакт;Начало;Окончание\n"
        "Полунин ОСАГО;Полунин;01.07.2026 03:00;31.07.2026 22:00\n".encode()
    )
    mapping = imports.suggest_mapping(table.headers, "tasks")
    lookups = imports.Lookups()
    client_id = uuid4()
    lookups.last_names["полунин"] = [client_id]
    monkeypatch.setattr(imports, "build_lookups", lambda session: lookups)
    values, errors = imports._task_values(table.rows[0], table.headers, mapping, {})
    assert errors == []
    assert values["start_date"] == date(2026, 7, 1)
    assert values["due_date"] == date(2026, 7, 31)
    assert imports._task_client(values, lookups) == client_id


def test_deals_import_creates_won_requests_linked_by_surname(monkeypatch):
    table = imports.parse_csv(
        '"Название","Контакт","Этап","Стоимость","Дата закрытия","Описание","Причина провала"\n'
        '"Чубинов ОСАГО","Чубинов","Успешно закрыто","7302.09","08.06.2025","МАКС через Инссмарт",""\n'.encode()
    )
    mapping = imports.suggest_mapping(table.headers, "deals")
    assert mapping["client_name"] == "Контакт" and mapping["close_date"] == "Дата закрытия"
    lookups = imports.Lookups()
    client_id = uuid4()
    lookups.last_names["чубинов"] = [client_id]
    monkeypatch.setattr(imports, "build_lookups", lambda session: lookups)
    added = []

    class DealSession:
        def add(self, obj):
            added.append(obj)

        def commit(self):
            pass

        def scalars(self, statement):
            return _Scalars([])

    result = imports.run_import(DealSession(), "deals", table, mapping, {})
    assert result == {"total": 1, "created": 1, "updated": 0, "skipped": 0, "errors": []}
    request = added[0]
    assert request.client_id == client_id
    assert request.status == "won"
    assert request.source == "deal"
    assert request.insurance_type == "osago"
    assert request.deal_amount == Decimal("7302.09")
    assert "Стоимость:" not in request.comment
    assert "Этап: Успешно закрыто" in request.comment


def test_deals_without_a_known_client_are_skipped(monkeypatch):
    table = imports.parse_csv(
        "Название;Контакт;Этап;Дата закрытия\nНеизвестный;Неттакого;Успешно закрыто;08.06.2025\n".encode()
    )
    mapping = imports.suggest_mapping(table.headers, "deals")
    monkeypatch.setattr(imports, "build_lookups", lambda session: imports.Lookups())
    preview = imports.preview_import(None, "deals", table, mapping, {})
    assert preview["counts"]["skip"] == 1


def test_import_page_offers_deals_and_describes_them():
    page = (ROOT / "src/auto_insurer/web/templates/import.html").read_text(encoding="utf-8")
    assert '<option value="deals">Сделки</option>' in page
    assert 'id="import-to-deals"' in page
    script = (STATIC / "import.js").read_text(encoding="utf-8")
    assert "state.kind !== 'deals'" in script
    assert "Сделки импортируются как заявки" in script
