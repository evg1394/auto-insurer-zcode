"""Exit button: the UI can stop the server, and only the UI can."""
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api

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


def test_script_asks_first_and_sends_the_token():
    script = (WEB / "static" / "shutdown.js").read_text(encoding="utf-8")
    assert "window.confirm" in script
    assert "X-CRM-Token" in script
    assert "/api/system/shutdown" in script
    assert "beforeunload" in script
    assert "innerHTML" not in script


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


def test_page_renders_the_token_from_the_server():
    api.app.state.shutdown_token = "rendered-token"
    try:
        response = TestClient(api.app).get("/settings/data")
        assert 'content="rendered-token"' in response.text
    finally:
        api.app.state.shutdown_token = None


def test_saving_a_client_does_not_trigger_the_leave_site_prompt():
    # The client editor redirects after saving. It closes the dialog and marks the navigation as
    # deliberate, otherwise the beforeunload guard shows the browser's «Leave site?» prompt.
    script = (WEB / "static" / "shutdown.js").read_text(encoding="utf-8")
    assert "window.__crmAllowUnload" in script
    app = (WEB / "static" / "app.js").read_text(encoding="utf-8")
    assert "window.__crmAllowUnload = true;" in app
    assert "modal.hidden = true;" in app
    assert "window.location.href = '/clients?open=' + editingClientId;" in app
