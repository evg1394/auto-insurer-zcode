"""Activity journal and the automation API token."""
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services import integrations
from auto_insurer.services.activity import record_event, serialize_event
from auto_insurer.services.api_access import PROVIDER
from auto_insurer.services.status_history import change_request_status

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"
TEMPLATES = ROOT / "src/auto_insurer/web/templates"


class FakeSession:
    def __init__(self):
        self.added = []

    def add(self, item):
        self.added.append(item)

    def scalar(self, statement):
        return None


def test_record_event_builds_a_journal_row():
    session = FakeSession()
    client_id, request_id = uuid4(), uuid4()
    event = record_event(
        session, "request.created",
        entity_type="request", entity_id=request_id,
        client_id=client_id, request_id=request_id,
        title="ОСАГО — Иванов", payload={"status": "draft"},
    )
    assert session.added == [event]
    assert event.kind == "request.created"
    assert event.entity_type == "request" and event.entity_id == request_id
    assert event.client_id == client_id and event.request_id == request_id
    assert event.source == "crm"


def test_event_title_is_shortened_to_the_column_size():
    session = FakeSession()
    event = record_event(session, "request.created", title="я" * 400)
    assert len(event.title) == 255


def test_serialize_event_exposes_strings_and_a_russian_label():
    event = SimpleNamespace(
        id=uuid4(), kind="policy.issued", entity_type="policy", entity_id=uuid4(),
        client_id=uuid4(), request_id=uuid4(), title="Согласие · КАСКО",
        payload={"premium": "42000"}, source="crm",
        created_at=datetime(2026, 11, 19, 10, 30, tzinfo=UTC),
    )
    data = serialize_event(event)
    assert data["kind_label"] == "Полис выпущен"
    assert data["created_at"] == "2026-11-19T10:30:00+00:00"
    assert isinstance(data["id"], str) and isinstance(data["client_id"], str)
    assert data["payload"] == {"premium": "42000"}


def test_status_change_is_journaled_with_old_and_new_status():
    session = FakeSession()
    request = SimpleNamespace(
        id=uuid4(), client_id=uuid4(), title="КАСКО — Иванов", status="draft",
    )
    changed = change_request_status(session, request, "calculating", "crm")
    assert changed is True and request.status == "calculating"
    event = next(item for item in session.added if getattr(item, "kind", "") == "request.status_changed")
    assert event.payload == {"from": "draft", "to": "calculating", "source": "crm"}
    assert event.client_id == request.client_id and event.request_id == request.id


def test_automation_provider_is_in_the_registry():
    assert PROVIDER in integrations.PROVIDERS
    assert integrations.SPECS[PROVIDER].generated is True
    assert "API-токен" in integrations.PROVIDERS[PROVIDER]


def test_token_endpoint_creates_an_automation_token(monkeypatch):
    monkeypatch.setattr(api.api_access_service, "generate_api_token", lambda session: "new-token")
    response = TestClient(api.app).post("/api/integrations/automation/token")
    assert response.status_code == 200
    assert response.json() == {"token": "new-token"}


def test_automation_api_requires_a_token(monkeypatch):
    monkeypatch.setattr(api.api_access_service, "verify_api_token", lambda session, token: False)
    assert TestClient(api.app).get("/api/automation/ping").status_code == 401
    assert TestClient(api.app).get("/api/automation/events").status_code == 401


def test_automation_events_are_returned_with_a_token(monkeypatch):
    monkeypatch.setattr(api.api_access_service, "verify_api_token", lambda session, token: True)
    event = SimpleNamespace(
        id=uuid4(), kind="client.created", entity_type="client", entity_id=uuid4(),
        client_id=uuid4(), request_id=None, title="Иванов Иван", payload=None, source="crm",
        created_at=datetime(2026, 11, 19, 9, tzinfo=UTC),
    )
    monkeypatch.setattr(api, "list_events", lambda session, **kwargs: [event])
    response = TestClient(api.app).get(
        "/api/automation/events", headers={"Authorization": "Bearer secret"}
    )
    assert response.status_code == 200
    assert response.json()[0]["kind"] == "client.created"
    assert response.json()[0]["kind_label"] == "Клиент создан"

    ping = TestClient(api.app).get(
        "/api/automation/ping", headers={"X-Automation-Token": "secret"}
    )
    assert ping.status_code == 200 and ping.json() == {"ok": True, "api": 1}


def test_automation_events_reject_a_bad_since(monkeypatch):
    monkeypatch.setattr(api.api_access_service, "verify_api_token", lambda session, token: True)
    response = TestClient(api.app).get("/api/automation/events?since=вчера")
    assert response.status_code == 400


def test_integrations_page_mentions_the_automation_token():
    script = (STATIC / "integrations.js").read_text(encoding="utf-8")
    assert "automation" in script and "API-токен" in script
    assert "/api/automation/events" in script
    page = (TEMPLATES / "integrations.html").read_text(encoding="utf-8")
    assert "integrations.js') }}?v=20261119-4" in page


def test_activity_events_migration_chain():
    migration = (ROOT / "alembic/versions/0039_activity_events.py").read_text(encoding="utf-8")
    assert 'revision = "0039_activity_events"' in migration
    assert 'down_revision = "0038_import_profiles"' in migration
    assert "activity_events" in migration and "op.drop_table" in migration
