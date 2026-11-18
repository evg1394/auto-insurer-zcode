"""Full-data backup: every table in one JSON file (no database needed for the builder)."""
import json
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.db import Base
from auto_insurer.models import Client, InsuranceRequest
from auto_insurer.services.backup import (
    FORMAT,
    VERSION,
    _convert_value,
    backup_bytes,
    backup_file_name,
    build_backup,
    preview_backup,
    validate_backup,
)


class _All:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self, statement):
        model = statement.column_descriptions[0]["entity"]
        return _All(self.rows.get(model, []))

    def scalar(self, statement):
        return 0


def _row(model, **values):
    names = [column.key for column in model.__mapper__.columns]
    return SimpleNamespace(**{name: values.get(name) for name in names})


def test_backup_contains_every_table():
    backup = build_backup(FakeSession({}))
    expected = {mapper.class_.__tablename__ for mapper in Base.registry.mappers}
    assert backup["format"] == FORMAT
    assert backup["version"] == VERSION
    assert set(backup["tables"]) == expected
    assert "clients" in backup["tables"] and "issued_policies" in backup["tables"]


def test_backup_serialises_dates_uuids_and_money():
    client_id = uuid4()
    session = FakeSession({
        Client: [_row(
            Client, id=client_id, last_name="Иванов", first_name="Иван",
            birth_date=date(1990, 5, 17), client_type="person", is_nonresident=False,
            created_at=datetime(2026, 11, 14, 9, 0, tzinfo=UTC),
        )],
        InsuranceRequest: [_row(
            InsuranceRequest, id=uuid4(), title="ОСАГО", insurance_type="osago",
            status="draft", source="manual", created_at=datetime(2026, 11, 14, tzinfo=UTC),
        )],
    })
    backup = build_backup(session, created_at=datetime(2026, 11, 17, 12, 0, tzinfo=UTC))
    row = backup["tables"]["clients"][0]
    assert row["id"] == str(client_id)
    assert row["birth_date"] == "1990-05-17"
    assert row["created_at"].startswith("2026-11-14T09:00")
    assert backup["created_at"] == "2026-11-17T12:00:00+00:00"
    assert backup["tables"]["requests"][0]["title"] == "ОСАГО"


def test_money_is_text_not_float():
    from auto_insurer.models import IssuedPolicy

    session = FakeSession({
        IssuedPolicy: [_row(
            IssuedPolicy, id=uuid4(), client_id=uuid4(), insurer_name="Росгосстрах",
            premium_amount=Decimal("8450.50"), status="issued", payment_status="paid",
            currency="RUB", issued_at=date(2026, 11, 20), start_date=date(2026, 12, 1),
            end_date=date(2027, 11, 30), created_at=datetime(2026, 11, 14, tzinfo=UTC),
        )],
    })
    backup = build_backup(session)
    assert backup["tables"]["issued_policies"][0]["premium_amount"] == "8450.50"


def test_backup_bytes_is_readable_json():
    payload = json.loads(backup_bytes(FakeSession({})).decode("utf-8"))
    assert payload["format"] == FORMAT
    assert isinstance(payload["tables"], dict)


def test_backup_file_name_has_the_date():
    assert backup_file_name(date(2026, 11, 17)) == "backup-2026-11-17.json"


def test_validate_rejects_foreign_or_broken_files():
    assert validate_backup({"format": "other", "version": VERSION, "tables": {}})
    assert validate_backup({"format": FORMAT, "version": 99, "tables": {}})
    assert validate_backup({})
    errors = validate_backup({"format": FORMAT, "version": VERSION, "tables": {"unknown": []}})
    assert any("неизвестные таблицы" in error for error in errors)
    bad_rows = validate_backup({"format": FORMAT, "version": VERSION, "tables": {"clients": ["x"]}})
    assert any("испорчена" in error for error in bad_rows)
    extra = validate_backup(
        {"format": FORMAT, "version": VERSION, "tables": {"clients": [{"secret": 1}]}}
    )
    assert any("неизвестные поля" in error for error in extra)


def test_preview_counts_rows_and_warns_about_missing_tables():
    payload = {
        "format": FORMAT,
        "version": VERSION,
        "created_at": "2026-11-17T12:00:00+00:00",
        "tables": {"clients": [{"id": "abc"}], "requests": []},
    }
    result = preview_backup(FakeSession({}), payload)
    assert result["ok"] is True
    assert result["incoming"]["clients"] == 1
    assert result["incoming"]["requests"] == 0
    assert result["total_rows"] == 1
    assert result["current"]["clients"] == 0
    assert any("нет таблиц" in warning for warning in result["warnings"])
    assert not any("заменены" in warning for warning in result["warnings"])  # nothing to replace
    assert result["created_at"] == "2026-11-17T12:00:00+00:00"


def test_preview_reports_a_broken_file():
    result = preview_backup(FakeSession({}), {"format": "other"})
    assert result["ok"] is False
    assert result["errors"] == [
        "Это не резервная копия Auto Insurer.",
        "Неподдерживаемая версия копии: None.",
        "В файле нет раздела с таблицами.",
    ]


def test_values_are_converted_back_to_their_column_types():
    clients = Base.metadata.tables["clients"]
    assert _convert_value(clients.c["birth_date"], "1990-05-17") == date(1990, 5, 17)
    assert str(_convert_value(clients.c["id"], "6f1c2c1a-1e4b-4a55-9a7c-2b6e2a2d9d10")) == (
        "6f1c2c1a-1e4b-4a55-9a7c-2b6e2a2d9d10"
    )
    policies = Base.metadata.tables["issued_policies"]
    assert _convert_value(policies.c["premium_amount"], "8450.50") == Decimal("8450.50")
    assert _convert_value(clients.c["birth_date"], "") is None
