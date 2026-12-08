"""Refusal reasons: settings, request reason and analytics."""
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api, web
from auto_insurer.schemas import RefusalReasonCreate, RefusalReasonUpdate

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _reason(**overrides):
    values = {
        "id": uuid4(), "label": "Слишком дорого", "is_active": True, "sort_order": 10,
        "created_at": datetime(2026, 11, 19, 9), "updated_at": datetime(2026, 11, 19, 9),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_reason_schema_validates_and_strips():
    assert RefusalReasonCreate(label="  Дорого  ").label == "Дорого"
    with pytest.raises(ValidationError):
        RefusalReasonCreate(label="   ")
    assert RefusalReasonUpdate(is_active=False).is_active is False
    with pytest.raises(ValidationError):
        RefusalReasonUpdate()


def test_settings_page_lists_reasons(monkeypatch):
    monkeypatch.setattr(web, "list_refusal_reasons", lambda session: [_reason()])
    body = TestClient(api.app).get("/settings/reasons").text
    assert "Причины отказа" in body and "Слишком дорого" in body
    assert "data-reason-new" in body and "data-reason-list" in body
    assert "reasons.js?v=20261119-1" in body
    assert "app.css?v=20261207-14" in body


def test_reasons_api_crud(monkeypatch):
    reason = _reason()
    monkeypatch.setattr(api, "list_refusal_reasons", lambda session, active_only=False: [reason])
    listed = TestClient(api.app).get("/api/refusal-reasons?active=true")
    assert listed.status_code == 200 and listed.json()[0]["label"] == "Слишком дорого"

    monkeypatch.setattr(api, "create_refusal_reason", lambda session, data: reason)
    assert TestClient(api.app).post(
        "/api/refusal-reasons", json={"label": "Новая причина"}
    ).status_code == 201

    def duplicate(session, data):
        raise ValueError("Такая причина уже есть.")

    monkeypatch.setattr(api, "create_refusal_reason", duplicate)
    assert TestClient(api.app).post(
        "/api/refusal-reasons", json={"label": "Дубликат"}
    ).status_code == 400

    monkeypatch.setattr(api, "update_refusal_reason", lambda session, rid, data: reason)
    assert TestClient(api.app).put(
        "/api/refusal-reasons/" + str(reason.id), json={"is_active": False}
    ).status_code == 200

    monkeypatch.setattr(api, "update_refusal_reason", lambda session, rid, data: None)
    assert TestClient(api.app).put(
        "/api/refusal-reasons/" + str(uuid4()), json={"is_active": False}
    ).status_code == 404

    monkeypatch.setattr(api, "delete_refusal_reason", lambda session, rid: True)
    assert TestClient(api.app).delete(
        "/api/refusal-reasons/" + str(reason.id)
    ).status_code == 204

    monkeypatch.setattr(api, "delete_refusal_reason", lambda session, rid: False)
    assert TestClient(api.app).delete(
        "/api/refusal-reasons/" + str(uuid4())
    ).status_code == 404


def test_request_refusal_endpoint(monkeypatch):
    request = SimpleNamespace(id=uuid4(), client_id=uuid4(), status="refused")
    updated = SimpleNamespace(
        id=request.id, client_id=request.client_id, client_name="Иванов Иван",
        insurance_type="kasko", status="refused", source="manual", title="КАСКО",
        start_date=date(2026, 11, 1), end_date=date(2027, 11, 1), comment=None,
        product_data_json=None, refusal_reason_id=None, refusal_comment="нет денег",
        closed_at=None, needs_fresh_calculation=False,
        created_at=datetime(2026, 11, 19, 9), updated_at=datetime(2026, 11, 19, 9),
        participants=[], objects=[],
    )
    monkeypatch.setattr(api, "set_request_refusal", lambda session, rid, data: updated)
    response = TestClient(api.app).post(
        f"/api/requests/{request.id}/refusal",
        json={"refusal_reason_id": None, "refusal_comment": "нет денег"},
    )
    assert response.status_code == 200
    assert response.json()["refusal_comment"] == "нет денег"

    def wrong_status(session, rid, data):
        raise ValueError("Причину можно указать только для отклонённой или отменённой заявки.")

    monkeypatch.setattr(api, "set_request_refusal", wrong_status)
    assert TestClient(api.app).post(
        f"/api/requests/{uuid4()}/refusal", json={"refusal_comment": "x"}
    ).status_code == 400

    monkeypatch.setattr(api, "set_request_refusal", lambda session, rid, data: None)
    assert TestClient(api.app).post(
        f"/api/requests/{uuid4()}/refusal", json={"refusal_comment": "x"}
    ).status_code == 404


def test_request_service_keeps_reason_only_for_terminal_statuses():
    source = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    assert 'if data.status in {"refused", "cancelled"}:' in source
    assert "request.refusal_reason_id = data.refusal_reason_id" in source
    assert "request.refusal_reason_id = None" in source
    assert "def set_request_refusal(" in source


def test_request_ui_has_the_reason_block():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    assert "renderRefusalSection" in script
    assert "/refusal'" in script
    assert "data-refusal-reason" in script and "data-refusal-comment" in script
    assert "Причина отказа/отмены" in script
    assert "request-refusal-section" in script
    assert "request-ui.js') }}?v=20261207-8" in (
        TEMPLATES / "request_page.html"
    ).read_text(encoding="utf-8")


def test_analytics_page_shows_reasons():
    source = (ROOT / "src/auto_insurer/services/analytics.py").read_text(encoding="utf-8")
    assert "RefusalReason.label" in source and '"refusals"' in source
    template = (TEMPLATES / "analytics.html").read_text(encoding="utf-8")
    assert "Причины отказа и отмены" in template and "data.refusals.rows" in template


def test_data_page_links_to_reasons():
    page = (TEMPLATES / "data.html").read_text(encoding="utf-8")
    assert 'href="/settings/reasons"' in page


def test_reasons_migration_chain():
    migration = (ROOT / "alembic/versions/0042_refusal_reasons.py").read_text(encoding="utf-8")
    assert 'revision = "0042_refusal_reasons"' in migration
    assert 'down_revision = "0041_policy_source"' in migration
    assert "refusal_reasons" in migration and "refusal_reason_id" in migration
    assert "op.drop_table" in migration
