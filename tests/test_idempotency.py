"""Idempotency keys: replay, key reuse, retention and the API middleware."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services import idempotency as idempotency_service

ROOT = Path(__file__).resolve().parents[1]


def _reason():
    return SimpleNamespace(
        id=uuid4(), label="Проверка", is_active=True, sort_order=0,
        created_at=datetime(2026, 11, 19, 9), updated_at=datetime(2026, 11, 19, 9),
    )


def test_key_normalization():
    assert idempotency_service.normalize_key(" n8n-request-0001 ") == "n8n-request-0001"
    assert idempotency_service.normalize_key("short") is None
    assert idempotency_service.normalize_key("with space inside") is None
    assert idempotency_service.normalize_key(None) is None


def test_retry_returns_the_stored_answer_and_does_not_call_the_service(monkeypatch):
    store = {}
    calls = []
    reason = _reason()

    def fake_find(session, key, *, method, path):
        return store.get(key)

    def fake_remember(session, key, *, method, path, status_code, body, content_type):
        stored = idempotency_service.StoredResponse(status_code, body, content_type)
        store[key] = stored
        return stored

    monkeypatch.setattr(idempotency_service, "find", fake_find)
    monkeypatch.setattr(idempotency_service, "remember", fake_remember)
    monkeypatch.setattr(api, "create_refusal_reason", lambda session, data: calls.append(data) or reason)

    client = TestClient(api.app)
    headers = {"Idempotency-Key": "n8n-reason-0001"}
    first = client.post("/api/refusal-reasons", json={"label": "Проверка"}, headers=headers)
    second = client.post("/api/refusal-reasons", json={"label": "Проверка"}, headers=headers)
    assert first.status_code == 201 and second.status_code == 201
    assert first.json() == second.json()
    assert len(calls) == 1
    assert second.headers.get("Idempotent-Replay") == "true"


def test_key_reuse_for_another_request_is_rejected(monkeypatch):
    def fake_find(session, key, *, method, path):
        raise idempotency_service.KeyReuse(
            "Этот Idempotency-Key уже использован для другого запроса."
        )

    monkeypatch.setattr(idempotency_service, "find", fake_find)
    response = TestClient(api.app).post(
        "/api/refusal-reasons",
        json={"label": "Проверка"},
        headers={"Idempotency-Key": "n8n-reason-0002"},
    )
    assert response.status_code == 409
    assert "Idempotency-Key" in response.json()["detail"]


def test_client_errors_are_not_stored(monkeypatch):
    remembered = []
    monkeypatch.setattr(idempotency_service, "find", lambda session, key, *, method, path: None)
    monkeypatch.setattr(
        idempotency_service, "remember",
        lambda session, key, **kwargs: remembered.append(key),
    )
    response = TestClient(api.app).post(
        "/api/refusal-reasons", json={"label": ""},
        headers={"Idempotency-Key": "n8n-reason-0003"},
    )
    assert response.status_code == 422
    assert remembered == []


def test_cleanup_removes_old_keys():
    class FakeSession:
        def __init__(self):
            self.executed = 0
            self.commits = 0

        def execute(self, statement):
            self.executed += 1
            return SimpleNamespace(rowcount=4)

        def commit(self):
            self.commits += 1

    session = FakeSession()
    assert idempotency_service.cleanup(session, days=7) == 4
    assert session.executed == 1 and session.commits == 1


def test_remember_uses_utf8_text():
    class FakeSession:
        def __init__(self):
            self.added, self.commits = [], 0

        def add(self, item):
            self.added.append(item)

        def commit(self):
            self.commits += 1

        def execute(self, statement):
            return SimpleNamespace(rowcount=0)

    session = FakeSession()
    stored = idempotency_service.remember(
        session, "n8n-reason-0004",
        method="POST", path="/api/refusal-reasons",
        status_code=201, body='{"label": "Дорого"}'.encode(),
        content_type="application/json",
    )
    assert session.added[0].response_body == '{"label": "Дорого"}'
    assert stored.status_code == 201


def test_middleware_is_documented_for_n8n():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    scenarios = (ROOT / "docs/N8N_LLM_SCENARIOS.md").read_text(encoding="utf-8")
    assert "Idempotency-Key" in readme
    assert "Idempotency-Key" in scenarios


def test_idempotency_migration_chain():
    migration = (ROOT / "alembic/versions/0043_idempotency_keys.py").read_text(encoding="utf-8")
    assert 'revision = "0043_idempotency_keys"' in migration
    assert 'down_revision = "0042_refusal_reasons"' in migration
    assert "idempotency_keys" in migration and "op.drop_table" in migration
