"""Browser assistant server side: pairing code, auth on every extension route, results storage."""
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.dialects import postgresql

from auto_insurer import api, config
from auto_insurer.db import get_session
from auto_insurer.schemas import ExtensionResultsIn, InsuranceQuoteCreate
from auto_insurer.services import browser_extension as ext


class FakeSession:
    def __init__(self):
        self.rows = {}

    def get(self, model, key):
        return self.rows.get(key)

    def add(self, row):
        self.rows[row.provider] = row

    def commit(self):
        pass


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_INSURER_SECRET_KEY_FILE", str(tmp_path / "k.key"))
    config.get_settings.cache_clear()
    session = FakeSession()
    api.app.dependency_overrides[get_session] = lambda: session
    yield TestClient(api.app), session
    api.app.dependency_overrides.clear()
    config.get_settings.cache_clear()


def test_pairing_token_is_shown_once_and_stored_encrypted(client):
    http, session = client
    token = http.post("/api/integrations/browser_extension/token").json()["token"]
    assert len(token) >= 32
    assert token not in repr(http.get("/api/integrations").json())
    assert token not in session.rows["browser_extension"].secret_encrypted
    assert ext.verify_token(session, token) is True
    assert ext.verify_token(session, token + "x") is False
    assert ext.verify_token(session, None) is False


def test_new_code_invalidates_the_old_one(client):
    http, session = client
    first = http.post("/api/integrations/browser_extension/token").json()["token"]
    second = http.post("/api/integrations/browser_extension/token").json()["token"]
    assert first != second and not ext.verify_token(session, first) and ext.verify_token(session, second)


def test_token_route_rejects_other_providers(client):
    http, _ = client
    assert http.post("/api/integrations/dadata/token").status_code == 400
    assert http.post("/api/integrations/nope/token").status_code == 404


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/api/extension/ping"),
        ("get", "/api/extension/requests"),
        ("get", f"/api/extension/requests/{uuid4()}/job"),
        ("post", f"/api/extension/requests/{uuid4()}/results"),
    ],
)
def test_every_extension_route_demands_the_code(client, method, path):
    http, _ = client
    kwargs = {"json": {"provider_code": "x", "offers": []}} if method == "post" else {}
    assert getattr(http, method)(path, **kwargs).status_code == 401
    http.post("/api/integrations/browser_extension/token")
    assert getattr(http, method)(path, headers={"X-Extension-Token": "wrong"}, **kwargs).status_code == 401


def test_ping_and_routing_with_valid_code(client, monkeypatch):
    http, _ = client
    headers = {"X-Extension-Token": http.post("/api/integrations/browser_extension/token").json()["token"]}
    assert http.get("/api/extension/ping", headers=headers).json() == {"ok": True, "api": 1}
    monkeypatch.setattr(ext, "list_open_requests", lambda s, limit=30: [{"id": "1"}])
    assert http.get("/api/extension/requests", headers=headers).json() == [{"id": "1"}]
    monkeypatch.setattr(ext, "get_job", lambda s, r: None)
    assert http.get(f"/api/extension/requests/{uuid4()}/job", headers=headers).status_code == 404
    monkeypatch.setattr(ext, "submit_results", lambda s, r, p: {"quotes": 1})
    body = {"provider_code": "demo", "offers": [{"insurer_name": "A", "premium_amount": "10"}]}
    assert http.post(f"/api/extension/requests/{uuid4()}/results", json=body, headers=headers).json() == {"quotes": 1}


def test_results_payload_validation():
    with pytest.raises(ValidationError):
        ExtensionResultsIn(provider_code="Bad Code!", offers=[])
    with pytest.raises(ValidationError):
        ExtensionResultsIn(provider_code="x", provider_type="manual")
    with pytest.raises(ValidationError):
        ExtensionResultsIn(provider_code="x", offers=[
            InsuranceQuoteCreate(insurer_name="A", premium_amount=Decimal(1), details_json={"x": "y" * 5000})
        ])


def test_submit_results_stores_offers_or_failed_attempt(monkeypatch):
    calls = {"quotes": 0, "failed": []}
    attempt = SimpleNamespace(id=uuid4())
    monkeypatch.setattr(ext, "create_calculation_attempt", lambda s, r, d: attempt)
    monkeypatch.setattr(ext, "create_quote", lambda s, r, a, o: calls.__setitem__("quotes", calls["quotes"] + 1))
    monkeypatch.setattr(ext, "mark_attempt_failed", lambda s, a, code, msg: calls["failed"].append((code, msg)))
    offers = [InsuranceQuoteCreate(insurer_name="A", premium_amount=Decimal(100))] * 2
    ok = ext.submit_results(None, uuid4(), ExtensionResultsIn(provider_code="demo", offers=offers))
    assert ok["status"] == "completed" and calls["quotes"] == 2
    empty = ext.submit_results(None, uuid4(), ExtensionResultsIn(provider_code="demo", offers=[]))
    assert empty["status"] == "failed" and calls["failed"][0][0] == "extension"
    err = ext.submit_results(None, uuid4(), ExtensionResultsIn(provider_code="demo", error="Вход не выполнен"))
    assert calls["failed"][1][1] == "Вход не выполнен"
    monkeypatch.setattr(ext, "create_calculation_attempt", lambda s, r, d: None)
    assert ext.submit_results(None, uuid4(), ExtensionResultsIn(provider_code="demo")) is None
    assert err["quotes"] == 0


def test_open_requests_query_compiles_for_postgresql():
    captured = []

    class Session:
        def execute(self, statement):
            captured.append(str(statement.compile(dialect=postgresql.dialect())))
            return SimpleNamespace(all=list)

    assert ext.list_open_requests(Session(), limit=500) == []
    assert "requests.status IN" in captured[0] and "LIMIT" in captured[0]
