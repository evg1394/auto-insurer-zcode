"""Update check: version comparison, 14-day cache and the help page."""
from datetime import UTC, datetime, timedelta
from pathlib import Path

from auto_insurer import api
from auto_insurer.services import updates
from auto_insurer.version import __version__

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def test_version_comparison():
    assert updates.is_newer("v0.1.2", "0.1.1")
    assert updates.is_newer("1.0.0", "0.9.9")
    assert not updates.is_newer("v0.1.1", "0.1.1")
    assert not updates.is_newer(None, "0.1.1")
    assert __version__ == "0.1.9"


def test_update_check_caches_success_and_returns_available(monkeypatch, tmp_path):
    cache = tmp_path / "update.json"
    monkeypatch.setattr(updates, "CACHE_FILE", cache)
    calls = []
    monkeypatch.setattr(
        updates, "_fetch_latest",
        lambda: (calls.append(1) or ("v0.1.10", "https://example.test/v0.1.10")),
    )
    moment = datetime(2026, 12, 9, tzinfo=UTC)
    first = updates.check_for_update(now=moment)
    assert first["available"] is True
    assert first["latest"] == "v0.1.10"
    assert calls == [1]
    second = updates.check_for_update(now=moment + timedelta(days=3))
    assert second["available"] is True and calls == [1]
    stale = updates.check_for_update(now=moment + timedelta(days=15))
    assert calls == [1, 1] and stale["available"] is True


def test_update_check_retries_after_failure_but_not_every_request(monkeypatch, tmp_path):
    monkeypatch.setattr(updates, "CACHE_FILE", tmp_path / "update.json")
    calls = []

    def boom():
        calls.append(1)
        raise OSError("offline")

    monkeypatch.setattr(updates, "_fetch_latest", boom)
    moment = datetime(2026, 12, 9, tzinfo=UTC)
    first = updates.check_for_update(now=moment)
    assert first["available"] is False and calls == [1]
    updates.check_for_update(now=moment + timedelta(hours=2))
    assert calls == [1]
    updates.check_for_update(now=moment + timedelta(days=2))
    assert calls == [1, 1]


def test_update_endpoint_and_help_page_are_registered():
    assert "/api/system/update" in api.app.openapi()["paths"]
    page = (WEB / "templates" / "help.html").read_text(encoding="utf-8")
    assert "Справка" in page and "github.com/evg1394/auto-insurer-zcode/wiki" in page
    for name in ("clients.html", "pipeline.html", "tasks.html", "data.html", "import.html", "reasons.html", "templates.html", "help.html"):
        text = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert text.count('href="/help"') == 1, name
        assert "update-check.js" in text, name
        assert "</span> Тема</button>" in text, name
    script = (WEB / "static" / "update-check.js").read_text(encoding="utf-8")
    assert "/api/system/update" in script and "auto-insurer-update-dismissed" in script
