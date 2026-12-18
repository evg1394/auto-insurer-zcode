"""Danger zone: confirmations, safety copies, preserved settings and page wiring."""
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services import maintenance

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"
UI = {"X-CRM-Token": "test-token"}


class FakeSession:
    def __init__(self):
        self.commits = 0

    def scalars(self, statement):
        return SimpleNamespace(all=list)

    def commit(self):
        self.commits += 1


def test_full_reset_preserves_configuration():
    assert set(maintenance.PRESERVED_ON_RESET) == {
        "integration_settings", "message_templates", "import_profiles"
    }
    assert maintenance.CONFIRM_PHRASE == "УДАЛИТЬ"


def test_safety_copy_is_written_before_deletion(tmp_path):
    session = FakeSession()
    path = maintenance.write_safety_copy(session, directory=tmp_path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["format"] == "auto-insurer-backup"
    assert payload["tables"] and all(rows == [] for rows in payload["tables"].values())
    assert path.name.startswith("before-danger-")


def test_safety_copy_failure_blocks_the_action(monkeypatch, tmp_path):
    blocker = tmp_path / "blocked"
    blocker.write_text("not a directory", encoding="utf-8")
    try:
        maintenance.write_safety_copy(FakeSession(), directory=blocker)
    except maintenance.MaintenanceError as error:
        assert "страховочную копию" in str(error)
    else:
        raise AssertionError("deletion must be refused when the safety copy cannot be written")


def test_api_refuses_deletions_without_confirmation():
    for path in (
        "/api/maintenance/tasks/delete",
        "/api/maintenance/requests/delete",
        "/api/maintenance/documents/delete",
        "/api/maintenance/clients/delete",
    ):
        response = TestClient(api.app).post(path, json={"confirm": False}, headers=UI)
        assert response.status_code == 400, path
        assert "не подтверждено" in response.text.lower()


def test_api_refuses_a_reset_with_the_wrong_word():
    response = TestClient(api.app).post(
        "/api/maintenance/reset", json={"confirm": "удалить всё"}, headers=UI
    )
    assert response.status_code == 400
    assert "УДАЛИТЬ" in response.text


def test_confirmed_actions_call_the_service(monkeypatch):
    calls = {}
    monkeypatch.setattr(api, "delete_all_tasks", lambda session: {"deleted": 3})
    monkeypatch.setattr(api, "delete_all_requests", lambda session: {"deleted": 2})
    monkeypatch.setattr(api, "delete_all_documents", lambda session: {"documents": 1, "files": 1})
    def fake_delete_clients(session, ids):
        calls["clients"] = ids
        return {"clients": 1}

    monkeypatch.setattr(api, "delete_clients", fake_delete_clients)
    monkeypatch.setattr(api, "reset_all", lambda session: {"total": 10, "files": 2})

    assert TestClient(api.app).post(
        "/api/maintenance/tasks/delete", json={"confirm": True}, headers=UI
    ).json() == {"deleted": 3}
    assert TestClient(api.app).post(
        "/api/maintenance/requests/delete", json={"confirm": True}, headers=UI
    ).json() == {"deleted": 2}
    assert TestClient(api.app).post(
        "/api/maintenance/documents/delete", json={"confirm": True}, headers=UI
    ).json()["files"] == 1

    one = uuid4()
    response = TestClient(api.app).post(
        "/api/maintenance/clients/delete", json={"confirm": True, "client_ids": [str(one)]},
        headers=UI,
    )
    assert response.status_code == 200 and calls["clients"] == [one]

    assert TestClient(api.app).post(
        "/api/maintenance/reset", json={"confirm": "УДАЛИТЬ"}, headers=UI
    ).json()["total"] == 10


def test_safety_copy_error_becomes_409(monkeypatch):
    def broken(session):
        raise maintenance.MaintenanceError("Не удалось сохранить страховочную копию, действие отменено.")

    monkeypatch.setattr(api, "delete_all_tasks", broken)
    response = TestClient(api.app).post(
        "/api/maintenance/tasks/delete", json={"confirm": True}, headers=UI
    )
    assert response.status_code == 409
    assert "страховочную копию" in response.text


def test_data_page_has_the_danger_zone():
    page = (TEMPLATES / "data.html").read_text(encoding="utf-8")
    assert 'id="danger-zone"' in page and "Опасная зона" in page
    for action in ("clients-selected", "clients-all", "requests", "tasks", "documents", "reset"):
        assert f'data-danger="{action}"' in page, action
    assert "danger-zone.js') }}?v=20261207-1" in page
    assert "app.css') }}?v=20261219-2" in page


def test_danger_script_confirms_and_uses_the_endpoints():
    script = (STATIC / "danger-zone.js").read_text(encoding="utf-8")
    for path in (
        "/api/maintenance/clients/delete",
        "/api/maintenance/requests/delete",
        "/api/maintenance/tasks/delete",
        "/api/maintenance/documents/delete",
        "/api/maintenance/reset",
    ):
        assert path in script, path
    assert "window.confirm" in script and "window.prompt" in script
    assert "УДАЛИТЬ" in script and "Страховочная копия" in script
    assert "/api/clients?limit=500" in script


def test_danger_zone_does_not_log_client_data():
    script = (STATIC / "danger-zone.js").read_text(encoding="utf-8")
    assert "console.log" not in script
    assert "innerHTML" in script  # only escaped markup is rendered
    assert "escapeHtml(client.id)" in script
