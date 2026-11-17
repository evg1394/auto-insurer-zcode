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
    backup_bytes,
    backup_file_name,
    build_backup,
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
            status="new", source="manual", created_at=datetime(2026, 11, 14, tzinfo=UTC),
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
