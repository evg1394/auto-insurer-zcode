"""DaData country suggestions: only Cyrillic names, no codes."""
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.services import dadata

ROOT = Path(__file__).resolve().parents[1]
UI = {"X-CRM-Token": "test-token"}


def test_suggest_countries_calls_the_country_endpoint(monkeypatch):
    captured = {}

    def fake_suggest(endpoint, query, count=5, credentials=None):
        captured.update(endpoint=endpoint, query=query, count=count)
        return []

    monkeypatch.setattr(dadata, "_suggest", fake_suggest)
    dadata.suggest_countries("тадж", count=7)
    assert captured == {"endpoint": "country", "query": "тадж", "count": 7}


def test_country_endpoint_returns_unique_names_only(monkeypatch):
    class _Credentials:
        available = True

    monkeypatch.setattr(
        api.integrations_service, "resolve_credentials",
        lambda session, provider: _Credentials(),
    )
    monkeypatch.setattr(
        api, "suggest_countries",
        lambda q, credentials=None: [
            {"value": "Таджикистан", "data": {"code": "TJ"}},
            {"value": "Таджикистан"},
            {"value": "Армения"},
            {"value": "  "},
        ],
    )
    client = TestClient(api.app, headers=UI)
    client.app.dependency_overrides[get_session] = lambda: object()
    try:
        response = client.get("/api/integrations/dadata/country?q=тадж")
    finally:
        client.app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.json()["suggestions"] == ["Таджикистан", "Армения"]
