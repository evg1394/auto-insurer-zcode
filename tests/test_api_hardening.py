"""API perimeter, upload limits, streaming download and version hygiene."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services import ocr_engine
from auto_insurer.version import __version__

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
UI = {"X-CRM-Token": "test-token"}


def test_fastapi_reports_the_release_version():
    assert api.app.version == __version__ == "0.3.5"


def test_remote_clients_are_not_served():
    response = TestClient(api.app, client=("10.0.0.5", 50000)).get("/")
    assert response.status_code == 403
    assert "только на этом компьютере" in response.json()["detail"]


def test_foreign_host_header_is_not_served():
    response = TestClient(api.app, base_url="http://evil.example").get("/")
    assert response.status_code == 403
    assert "локальному адресу" in response.json()["detail"]


def test_remote_automation_uses_its_api_token_for_api_only(monkeypatch):
    monkeypatch.setattr(
        api.api_access_service, "verify_api_token",
        lambda session, token: token == "auto-token",
    )
    monkeypatch.setattr(api, "backup_bytes", lambda session: b"{}")
    remote = TestClient(api.app, client=("10.0.0.5", 50000))
    assert remote.get("/").status_code == 403
    assert remote.get("/api/automation/ping").status_code == 401
    assert remote.get(
        "/api/automation/ping", headers={"Authorization": "Bearer auto-token"}
    ).status_code == 200
    assert remote.get(
        "/api/backup.json", headers={"Authorization": "Bearer auto-token"}
    ).status_code == 200
    assert remote.get(
        "/api/maintenance/storage", headers={"X-Automation-Token": "auto-token"}
    ).status_code == 403
    assert remote.get(
        "/api/integrations", headers={"X-Automation-Token": "auto-token"}
    ).status_code == 403


def test_sensitive_prefixes_need_the_page_token(monkeypatch):
    monkeypatch.setattr(api, "storage_overview", lambda session: {"database_bytes": 1})
    bare = TestClient(api.app)
    for path in (
        "/api/maintenance/storage", "/api/integrations", "/api/backup.json",
        "/api/automation/renewal-backfill",
    ):
        assert bare.get(path).status_code == 403, path
        assert bare.get(path, headers={"X-CRM-Token": "wrong"}).status_code == 403, path
    allowed = bare.get("/api/maintenance/storage", headers=UI)
    assert allowed.status_code == 200
    assert allowed.json() == {"database_bytes": 1}


def test_upload_limit_is_enforced_while_streaming_without_content_length(monkeypatch):
    monkeypatch.setattr(api.settings, "ocr_enabled", True)

    def chunks():
        yield b"x" * (ocr_engine.MAX_BYTES - 1)
        yield b"xy"

    response = TestClient(api.app).post("/api/ocr/document", content=chunks())
    assert response.status_code == 413
    assert "больше 20 МБ" in response.json()["detail"]


def test_document_download_is_streamed_from_disk(monkeypatch, tmp_path):
    stored = tmp_path / "scan.pdf"
    stored.write_bytes(b"%PDF-1.4 streamed")
    record = SimpleNamespace(file_name="скан.pdf", content_type="application/pdf")
    monkeypatch.setattr(api.document_files, "open_document", lambda *a: object())
    monkeypatch.setattr(api.document_files, "read_file", lambda *a, **k: (stored, record))
    api.app.dependency_overrides[api.get_session] = lambda: object()
    try:
        response = TestClient(api.app).get(
            f"/api/clients/{uuid4()}/documents/{uuid4()}/file"
        )
    finally:
        api.app.dependency_overrides.clear()
    assert response.status_code == 200
    assert response.content == b"%PDF-1.4 streamed"
    assert response.headers["content-type"].startswith("application/pdf")


def test_scripts_send_the_page_token_to_protected_endpoints():
    for name in ("data.js", "danger-zone.js", "integrations.js", "app.js"):
        script = (WEB / "static" / name).read_text(encoding="utf-8")
        assert "X-CRM-Token" in script, name
    shutdown_script = (WEB / "static" / "shutdown.js").read_text(encoding="utf-8")
    assert "a[href^=\"/api/backup\"]" in shutdown_script
    assert "fetch(link.href, { headers: { 'X-CRM-Token': token } })" in shutdown_script
