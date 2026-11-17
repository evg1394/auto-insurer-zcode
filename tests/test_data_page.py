"""Data page: backup download, restore flow, and the safety rules around it."""
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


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
        "/api/backup/restore", json={"backup": {"format": "x"}, "confirm": False}
    )
    assert response.status_code == 400
    assert "не подтверждено" in response.text.lower()
