"""Policies a client brought from another agent: adding, reminders and display."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api
from auto_insurer.schemas import ExternalPolicyCreate
from auto_insurer.services import automation
from auto_insurer.services.portfolio_export import build_policies_csv
from auto_insurer.services.renewals import RenewalRow

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"
TODAY = date(2026, 11, 19)


class FakeSession:
    def __init__(self, existing=None):
        self.existing, self.added = existing, []

    def scalar(self, statement):
        return self.existing

    def add(self, entity):
        self.added.append(entity)


def _external(**overrides):
    values = {
        "insurer_name": "Росгосстрах", "product_name": "ОСАГО", "policy_number": "EXT-1",
        "payment_status": "paid", "premium_amount": "8450.50",
        "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01",
    }
    values.update(overrides)
    return ExternalPolicyCreate(**values)


def _policy(**overrides):
    values = {
        "id": uuid4(), "client_id": uuid4(), "request_id": None, "status": "active",
        "insurer_name": "Росгосстрах", "policy_number": "EXT-1",
        "end_date": date(2027, 6, 1), "source": "external", "vehicle_id": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _policy_read(**overrides):
    policy = _policy(**overrides)
    payload = {
        "id": policy.id, "request_id": None, "client_id": policy.client_id,
        "vehicle_id": None, "quote_id": None, "insurer_name": policy.insurer_name,
        "product_name": "ОСАГО", "policy_number": policy.policy_number,
        "status": "active", "payment_status": "paid", "source": "external",
        "premium_amount": Decimal("8450.50"), "commission_amount": None,
        "currency": "RUB", "issued_at": date(2026, 6, 1),
        "start_date": date(2026, 6, 2), "end_date": policy.end_date,
        "notes": None, "created_at": datetime(2026, 11, 19, 9),
        "updated_at": datetime(2026, 11, 19, 9),
    }
    payload.update(overrides)
    return SimpleNamespace(**payload)


def test_external_policy_schema_validates_dates_and_insurer():
    assert _external().insurer_name == "Росгосстрах"
    assert _external(policy_number="  ").policy_number is None
    with pytest.raises(ValidationError):
        _external(insurer_name=" ")
    with pytest.raises(ValidationError):
        _external(end_date="2026-05-01")
    with pytest.raises(ValidationError):
        _external(premium_amount="0")


def test_external_policy_gets_a_renewal_task_linked_to_the_policy():
    session = FakeSession()
    policy = _policy(end_date=date(2027, 6, 1))
    task = automation.ensure_client_renewal_task(session, policy, TODAY)
    assert task is not None and session.added == [task]
    assert task.request_id is None and task.policy_id == policy.id
    assert task.client_id == policy.client_id and task.task_type == "renewal"
    assert task.due_date == date(2027, 4, 2)  # 60 days before the end
    assert "до 01.06.2027" in task.title and "не у нас" in task.description


def test_renewal_task_is_not_created_twice_or_for_a_crm_policy():
    assert automation.ensure_client_renewal_task(FakeSession(existing=uuid4()), _policy(), TODAY) is None
    assert automation.ensure_client_renewal_task(FakeSession(), _policy(request_id=uuid4()), TODAY) is None


def test_api_adds_a_policy_to_the_client(monkeypatch):
    client_id = uuid4()
    monkeypatch.setattr(api, "create_client_policy", lambda session, cid, data: _policy_read())
    response = TestClient(api.app).post(
        f"/api/clients/{client_id}/policies",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    )
    assert response.status_code == 201
    assert response.json()["source"] == "external"

    def duplicate(session, cid, data):
        raise ValueError("Полис этой страховой компании с таким номером уже записан.")

    monkeypatch.setattr(api, "create_client_policy", duplicate)
    assert TestClient(api.app).post(
        f"/api/clients/{client_id}/policies",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    ).status_code == 400

    monkeypatch.setattr(api, "create_client_policy", lambda session, cid, data: None)
    assert TestClient(api.app).post(
        f"/api/clients/{client_id}/policies",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    ).status_code == 404


def test_client_page_offers_the_add_policy_drawer():
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "data-policy-add" in page and "data-policy-add-drawer" in page
    for name in ("insurer_name", "policy_number", "premium_amount", "start_date", "end_date",
                 "vehicle_id", "payment_status", "notes"):
        assert f'name="{name}"' in page, name
    assert "client-policy.js') }}?v=20261119-1" in page
    assert "внешний" in page


def test_add_policy_script_posts_to_the_client():
    script = (STATIC / "client-policy.js").read_text(encoding="utf-8")
    assert "/api/clients/' + clientId + '/policies'" in script
    assert "fetch(" in script and "method: 'POST'" in script
    assert "Полис добавлен" in script and "window.location.reload" in script
    assert "data-policy-add" in script
    assert "getTimezoneOffset" in script  # dates are local, not UTC-shifted


def test_external_policies_are_outside_sales_analytics():
    source = (ROOT / "src/auto_insurer/services/analytics.py").read_text(encoding="utf-8")
    assert source.count('IssuedPolicy.source == "crm"') >= 4


def test_renewal_row_marks_external_policies():
    row = RenewalRow(
        policy_id=uuid4(), client_id=uuid4(), client_name="Иванов",
        insurer_name="Росгосстрах", product_name="ОСАГО", policy_number="EXT-1",
        vehicle_name=None, end_date=date(2027, 6, 1), days_left=190,
        premium_text="8 450,50", commission_text="0,00", premium_amount=Decimal("8450.50"),
        commission_amount=Decimal(0), request_id=None, bucket=60, source="external",
    )
    assert row.is_external is True


def test_portfolio_export_names_the_source():
    csv_text = build_policies_csv([{"insurer_name": "Росгосстрах", "source": "external"}])
    assert "Источник" in csv_text.split("\r\n")[0]
    assert "Внешний" in csv_text


def test_policy_source_migration_chain():
    migration = (ROOT / "alembic/versions/0041_policy_source.py").read_text(encoding="utf-8")
    assert 'revision = "0041_policy_source"' in migration
    assert 'down_revision = "0040_task_policy_link"' in migration
    assert "add_column" in migration and "drop_column" in migration
    assert "server_default" in migration
