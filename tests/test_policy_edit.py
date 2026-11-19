"""Editing and deleting a recorded policy."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api
from auto_insurer.schemas import PolicyEdit
from auto_insurer.services.maintenance import MaintenanceError

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


def _edit(**overrides):
    values = {
        "insurer_name": "Росгосстрах", "product_name": "ОСАГО", "policy_number": "P-1",
        "status": "active", "payment_status": "paid", "premium_amount": "8450.50",
        "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01",
    }
    values.update(overrides)
    return PolicyEdit(**values)


def _policy_read(**overrides):
    values = {
        "id": uuid4(), "request_id": None, "client_id": uuid4(), "vehicle_id": None,
        "quote_id": None, "insurer_name": "Росгосстрах", "product_name": "ОСАГО",
        "policy_number": "P-1", "status": "active", "payment_status": "paid",
        "source": "external", "premium_amount": Decimal("8450.50"),
        "commission_amount": None, "currency": "RUB", "issued_at": date(2026, 6, 1),
        "start_date": date(2026, 6, 2), "end_date": date(2027, 6, 1), "notes": None,
        "created_at": datetime(2026, 11, 19, 9), "updated_at": datetime(2026, 11, 19, 9),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_policy_edit_schema_validates_dates_and_insurer():
    assert _edit().policy_number == "P-1"
    assert _edit(policy_number="  ").policy_number is None
    with pytest.raises(ValidationError):
        _edit(insurer_name=" ")
    with pytest.raises(ValidationError):
        _edit(end_date="2026-05-01")
    with pytest.raises(ValidationError):
        _edit(status="unknown")


def test_update_policy_endpoint(monkeypatch):
    policy = _policy_read()
    monkeypatch.setattr(api, "update_policy", lambda session, pid, data: policy)
    response = TestClient(api.app).put(
        f"/api/policies/{policy.id}",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    )
    assert response.status_code == 200
    assert response.json()["policy_number"] == "P-1"

    def duplicate(session, pid, data):
        raise ValueError("Полис этой страховой компании с таким номером уже записан.")

    monkeypatch.setattr(api, "update_policy", duplicate)
    assert TestClient(api.app).put(
        f"/api/policies/{policy.id}",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    ).status_code == 400

    monkeypatch.setattr(api, "update_policy", lambda session, pid, data: None)
    assert TestClient(api.app).put(
        f"/api/policies/{uuid4()}",
        json={"insurer_name": "Росгосстрах", "premium_amount": "8450.50",
              "issued_at": "2026-06-01", "start_date": "2026-06-02", "end_date": "2027-06-01"},
    ).status_code == 404


def test_delete_policy_endpoint(monkeypatch):
    policy_id = uuid4()
    assert TestClient(api.app).post(
        f"/api/policies/{policy_id}/delete", json={"confirm": False}
    ).status_code == 400

    monkeypatch.setattr(
        api, "delete_policy",
        lambda session, pid: {"deleted": True, "tasks_cancelled": 1, "safety_copy": "data/backups/x.json"},
    )
    response = TestClient(api.app).post(
        f"/api/policies/{policy_id}/delete", json={"confirm": True}
    )
    assert response.status_code == 200 and response.json()["tasks_cancelled"] == 1

    monkeypatch.setattr(api, "delete_policy", lambda session, pid: None)
    assert TestClient(api.app).post(
        f"/api/policies/{uuid4()}/delete", json={"confirm": True}
    ).status_code == 404

    def broken(session, pid):
        raise MaintenanceError("Не удалось сохранить страховочную копию, действие отменено.")

    monkeypatch.setattr(api, "delete_policy", broken)
    assert TestClient(api.app).post(
        f"/api/policies/{policy_id}/delete", json={"confirm": True}
    ).status_code == 409


def test_service_updates_policy_and_syncs_the_reminder():
    source = (ROOT / "src/auto_insurer/services/issued_policies.py").read_text(encoding="utf-8")
    start = source.index("def update_policy(")
    body = source[start:source.index("def delete_policy(")]
    assert "session.flush()" in body
    assert "_sync_renewal_task(session, policy)" in body
    assert '"policy.updated"' in body
    assert "Выбранный автомобиль не связан с клиентом." in body


def test_service_deletes_with_a_safety_copy_and_cancels_tasks():
    source = (ROOT / "src/auto_insurer/services/issued_policies.py").read_text(encoding="utf-8")
    start = source.index("def delete_policy(")
    body = source[start:source.index("def update_issued_policy(")]
    assert "write_safety_copy(session)" in body
    assert "task.status = \"cancelled\"" in body
    assert '"policy.deleted"' in body
    assert "session.delete(policy)" in body


def test_reminder_task_follows_the_edited_dates():
    source = (ROOT / "src/auto_insurer/services/issued_policies.py").read_text(encoding="utf-8")
    start = source.index("def _sync_renewal_task(")
    body = source[start:source.index("def update_policy(")]
    assert "renewal_task_dates(policy.end_date" in body
    assert "task.title = _renewal_title(policy)" in body
    assert "ensure_client_renewal_task(session, policy)" in body


def test_policy_detail_exposes_the_vehicle_for_the_edit_form():
    source = (ROOT / "src/auto_insurer/services/renewals.py").read_text(encoding="utf-8")
    assert '"vehicle_id": policy.vehicle_id' in source


def test_drawer_has_edit_and_delete():
    script = (STATIC / "policy-drawer.js").read_text(encoding="utf-8")
    assert "data-drawer-edit" in script and "data-drawer-delete" in script
    assert "'/api/policies/' + policy.id" in script
    assert "'/api/policies/' + policy.id + '/delete'" in script
    assert "method: 'PUT'" in script and "confirm: true" in script
    assert "renderEdit" in script and "deletePolicy" in script
    assert 'name="payment_status"' in script and 'name="vehicle_id"' in script
    assert "Изменить полис" in script and "Удалить полис" in script
