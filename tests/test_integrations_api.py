"""Integrations API: routes, no secret leakage, adapter uses stored credentials."""
import json

import pytest
from fastapi.testclient import TestClient

from auto_insurer import api, config
from auto_insurer.db import get_session
from auto_insurer.services import dadata
from auto_insurer.services.integrations import Credentials

UI = {"X-CRM-Token": "test-token"}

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
    monkeypatch.setenv("AUTO_INSURER_DADATA_API_KEY", "")
    config.get_settings.cache_clear()
    session = FakeSession()
    api.app.dependency_overrides[get_session] = lambda: session
    yield TestClient(api.app, headers=UI)
    api.app.dependency_overrides.clear()
    config.get_settings.cache_clear()


def test_list_update_and_no_secret_in_responses(client):
    assert client.get("/api/integrations").json()[0]["configured"] is False
    response = client.put("/api/integrations/dadata", json={"secret": "TOP-SECRET-1", "enabled": True})
    assert response.status_code == 200
    assert response.json()["available"] is True
    for path in ("/api/integrations", "/api/integrations/dadata/status"):
        assert "TOP-SECRET-1" not in client.get(path).text
    assert "TOP-SECRET-1" not in response.text


def test_clear_secret_and_unknown_provider(client):
    client.put("/api/integrations/dadata", json={"secret": "abc"})
    assert client.delete("/api/integrations/dadata/secret").json()["configured"] is False
    assert client.put("/api/integrations/nope", json={}).status_code == 404
    assert client.post("/api/integrations/nope/check").status_code == 404


def test_check_without_key_reports_failure_without_network(client, monkeypatch):
    monkeypatch.setattr(dadata, "urlopen", lambda *a, **k: (_ for _ in ()).throw(AssertionError("net")))
    result = client.post("/api/integrations/dadata/check").json()
    assert result["last_check_ok"] is False and "Ключ" in result["last_check_message"]


def test_check_success_and_unavailable(monkeypatch):
    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps({"suggestions": []}).encode()

    monkeypatch.setattr(dadata, "urlopen", lambda *a, **k: Resp())
    assert dadata.check_connection(Credentials(True, "k"))[0] is True

    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(dadata, "urlopen", boom)
    ok, message = dadata.check_connection(Credentials(True, "SECRETKEY"))
    assert ok is False and "SECRETKEY" not in message
    assert dadata.check_connection(Credentials(False, "k"))[0] is False


def test_adapter_uses_passed_credentials_in_header(monkeypatch):
    seen = {}

    class Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b'{"suggestions": [{"value": "x"}]}'

    def fake(request, timeout):
        seen["auth"] = request.get_header("Authorization")
        seen["timeout"] = timeout
        return Resp()

    monkeypatch.setattr(dadata, "urlopen", fake)
    assert dadata.suggest_addresses("Москва", credentials=Credentials(True, "dbkey")) == [{"value": "x"}]
    assert seen == {"auth": "Token dbkey", "timeout": 4}
    assert dadata.suggest_addresses("Москва", credentials=Credentials(False, "dbkey")) == []
