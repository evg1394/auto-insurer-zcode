"""Data page: backup archive download, restore flow, and the safety rules around it."""
import base64
import io
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
UI = {"X-CRM-Token": "test-token"}


def test_page_renders_and_loads_script():
    response = TestClient(api.app).get("/settings/data")
    assert response.status_code == 200
    assert "Данные" in response.text
    assert 'id="backup-file"' in response.text
    assert 'id="restore-backup"' in response.text
    assert 'disabled' in response.text
    assert "/static/data.js?v=" in response.text


def test_every_page_links_to_the_data_page():
    for name in ("index.html", "clients.html", "pipeline.html", "integrations.html", "data.html"):
        page = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert 'href="/settings/data"' in page, f"{name} has no link to the data page"


def test_script_renders_no_html_from_the_backup_file_or_logs():
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script
    assert "console.log" not in script
    assert "textContent" in script
    assert "backup: parsed" in script


def test_restore_requires_an_explicit_confirmation():
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "window.confirm" in script
    assert "confirm: true" in script
    page = (WEB / "templates" / "data.html").read_text(encoding="utf-8")
    assert "data/backups" in page  # the safety copy is explained before the action


def test_api_refuses_a_restore_without_confirmation():
    response = TestClient(api.app).post(
        "/api/backup/restore", json={"backup": {"format": "x"}, "confirm": False},
        headers=UI,
    )
    assert response.status_code == 400
    assert "не подтверждено" in response.text.lower()


class EmptySession:
    """A database with no rows: enough for building and previewing an archive."""

    def scalars(self, statement):
        return SimpleNamespace(all=list)

    def scalar(self, statement):
        return 0


def test_download_is_an_archive_with_scans_by_default():
    response = TestClient(api.app).get("/settings/data")
    assert 'id="download-backup" href="/api/backup.zip"' in response.text
    assert 'id="backup-scans" type="checkbox" checked' in response.text
    assert 'id="backup-scans-warning" hidden' in response.text
    assert "noscans" in response.text and "data/documents" in response.text
    assert "data.js?v=20261207-2" in response.text


def test_home_page_offers_the_archive():
    page = (WEB / "templates" / "index.html").read_text(encoding="utf-8")
    assert 'href="/api/backup.zip" download' in page
    assert "/api/backup.json" not in page


def test_script_switches_the_link_and_reads_archives():
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "'/api/backup.zip?scans=0'" in script
    assert "scansWarning.hidden = withScans" in script
    assert "'/api/backup/archive/preview'" in script and "'/api/backup/archive/restore'" in script
    assert "{ backup, confirm: true }" in script  # the old JSON restore still works
    assert "innerHTML" not in script


def test_trash_card_lists_and_restores_hidden_clients():
    page = (WEB / "templates" / "data.html").read_text(encoding="utf-8")
    assert 'id="trash-clients"' in page and "Корзина" in page
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "/api/trash/clients" in script and "/restore" in script
    assert "Восстановить" in script and "Корзина пуста" in script
    assert "innerHTML" not in script


def test_trash_lists_deleted_tasks_and_policies():
    page = (WEB / "templates" / "data.html").read_text(encoding="utf-8")
    assert 'id="trash-items"' in page and "Удалённые задачи и полисы" in page
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "/api/trash/items" in script
    assert "Удалить навсегда" in script and "window.confirm" in script
    assert "innerHTML" not in script


def test_storage_card_shows_sizes_and_cleans_garbage():
    page = (WEB / "templates" / "data.html").read_text(encoding="utf-8")
    assert 'id="storage-overview"' in page and 'id="cleanup-garbage"' in page
    assert "Размер данных и очистка" in page
    script = (WEB / "static" / "data.js").read_text(encoding="utf-8")
    assert "/api/maintenance/storage" in script and "/api/maintenance/cleanup" in script
    assert "formatBytes" in script and "window.confirm" in script
    assert "trash_clients" in script
    assert "innerHTML" not in script


def test_archive_endpoints():
    client = TestClient(api.app)
    client.app.dependency_overrides[get_session] = lambda: EmptySession()
    try:
        full = client.get("/api/backup.zip", headers=UI)
        assert full.status_code == 200 and full.headers["content-type"].startswith("application/zip")
        assert 'filename="backup-' in full.headers["content-disposition"]
        assert "noscans" not in full.headers["content-disposition"]
        names = zipfile.ZipFile(io.BytesIO(full.content)).namelist()
        assert "backup.json" in names and "manifest.json" in names

        lean = client.get("/api/backup.zip?scans=0", headers=UI)
        assert "noscans" in lean.headers["content-disposition"]
        archive = zipfile.ZipFile(io.BytesIO(lean.content))
        assert sorted(archive.namelist()) == ["backup.json", "manifest.json"]
        assert json.loads(archive.read("manifest.json"))["scans"] == "excluded"

        encoded = base64.b64encode(full.content).decode()
        preview = client.post("/api/backup/archive/preview", json={"archive": encoded}, headers=UI)
        assert preview.status_code == 200 and preview.json()["ok"] is True
        assert preview.json().get("scans_count") == 0

        assert client.post("/api/backup/archive/restore", json={"archive": encoded}, headers=UI).status_code == 400
        bad = client.post("/api/backup/archive/preview", json={"archive": "not base64!"}, headers=UI)
        assert bad.status_code == 400 and "не читается" in bad.json()["detail"]
        foreign = client.post(
            "/api/backup/archive/preview", json={"archive": base64.b64encode(b"hello").decode()},
            headers=UI,
        )
        assert foreign.json() == {"ok": False, "errors": ["Это не ZIP-архив резервной копии Auto Insurer."]}
    finally:
        client.app.dependency_overrides.clear()
