"""Exit button: the UI can stop the server, and only the UI can."""
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from auto_insurer import api, main

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class FakeServer:
    def __init__(self):
        self.should_exit = False


def test_every_page_has_the_exit_control_and_the_token():
    for name in ("index.html", "clients.html", "pipeline.html", "integrations.html", "data.html",
                 "client_360.html", "request_page.html", "renewals.html", "import.html"):
        page = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert 'name="crm-shutdown-token"' in page, f"{name} has no shutdown token"
        assert "data-exit" in page, f"{name} has no exit button"
        assert "/shutdown.js" in page, f"{name} does not load the exit script"


def test_script_sends_the_token_without_blocking_dialogs():
    script = (WEB / "static" / "shutdown.js").read_text(encoding="utf-8")
    assert "window.confirm" not in script
    assert "beforeunload" not in script
    assert "window.alert" not in script
    assert "X-CRM-Token" in script
    assert "/api/system/shutdown" in script
    assert "/api/system/heartbeat" in script
    assert "/api/system/leaving" in script
    assert "innerHTML" not in script


def test_browser_close_signal_and_heartbeat_clear_it():
    server = FakeServer()
    api.app.state.server = server
    api.app.state.shutdown_token = "secret-token"
    try:
        client = TestClient(api.app)
        response = client.post(
            "/api/system/leaving", headers={"X-CRM-Token": "secret-token"}
        )
        assert response.status_code == 200
        assert api.app.state.leaving_at is not None
        response = client.post(
            "/api/system/heartbeat", headers={"X-CRM-Token": "secret-token"}
        )
        assert response.status_code == 200
        assert api.app.state.leaving_at is None
        assert client.post("/api/system/leaving").status_code == 403
    finally:
        api.app.state.server = None
        api.app.state.shutdown_token = None
        api.app.state.leaving_at = None


def test_shutdown_is_unavailable_without_a_running_server():
    api.app.state.server = None
    api.app.state.shutdown_token = None
    response = TestClient(api.app).post("/api/system/shutdown")
    assert response.status_code == 503


def test_shutdown_needs_the_page_token():
    server = FakeServer()
    api.app.state.server = server
    api.app.state.shutdown_token = "secret-token"
    try:
        client = TestClient(api.app)
        assert client.post("/api/system/shutdown").status_code == 403
        assert client.post(
            "/api/system/shutdown", headers={"X-CRM-Token": "wrong"}
        ).status_code == 403
        assert server.should_exit is False
        response = client.post(
            "/api/system/shutdown", headers={"X-CRM-Token": "secret-token"}
        )
        assert response.status_code == 200
        assert response.json() == {"status": "closing"}
        assert server.should_exit is True
    finally:
        api.app.state.server = None
        api.app.state.shutdown_token = None


def test_watchdog_stops_after_leaving():
    server = FakeServer()
    api.app.state.leaving_at = time.monotonic() - 11
    api.app.state.last_heartbeat = time.monotonic()
    try:
        main.watch_browser_close(server, leaving_grace=10)
        assert server.should_exit is True
    finally:
        api.app.state.leaving_at = None
        api.app.state.last_heartbeat = None


class _StopWatch(Exception):
    pass


def test_watchdog_ignores_a_stale_heartbeat(monkeypatch):
    server = FakeServer()
    api.app.state.leaving_at = None
    api.app.state.last_heartbeat = time.monotonic() - 10_000

    def stop(_seconds):
        raise _StopWatch

    monkeypatch.setattr(main.time, "sleep", stop)
    try:
        with pytest.raises(_StopWatch):
            main.watch_browser_close(server)
        assert server.should_exit is False
    finally:
        api.app.state.leaving_at = None
        api.app.state.last_heartbeat = None


def test_watchdog_clears_stale_signals_after_sleep(monkeypatch):
    server = FakeServer()
    api.app.state.leaving_at = 50.0
    api.app.state.last_heartbeat = 50.0
    ticks = iter([100.0, 200.0])
    monkeypatch.setattr(main.time, "monotonic", lambda: next(ticks))

    def stop(_seconds):
        raise _StopWatch

    monkeypatch.setattr(main.time, "sleep", stop)
    try:
        with pytest.raises(_StopWatch):
            main.watch_browser_close(server)
        assert server.should_exit is False
        assert api.app.state.leaving_at is None
    finally:
        api.app.state.leaving_at = None
        api.app.state.last_heartbeat = None


def test_page_renders_the_token_from_the_server():
    api.app.state.shutdown_token = "rendered-token"
    try:
        response = TestClient(api.app).get("/settings/data")
        assert 'content="rendered-token"' in response.text
    finally:
        api.app.state.shutdown_token = None


def test_saving_a_client_navigates_normally():
    app = (WEB / "static" / "app.js").read_text(encoding="utf-8")
    assert "window.__crmAllowUnload = true;" in app
    assert "modal.hidden = true;" in app
    assert "window.location.href = '/clients?open=' + editingClientId;" in app
