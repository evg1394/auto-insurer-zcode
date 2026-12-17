"""Browser reminders: the JSON feed, the page script and the bell next to the version."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services.daily_summary import DailySummary

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def _summary() -> DailySummary:
    overdue = [
        {
            "id": uuid4(), "title": "Просроченная", "client_name": "Клиент",
            "due_date": date(2026, 11, 17), "request_id": None,
        }
    ]
    renewals = [
        SimpleNamespace(
            policy_id=uuid4(), client_id=uuid4(), client_name="Клиент", insurer_name="СК",
            product_name="ОСАГО", policy_number="1", end_date=date(2026, 11, 29),
            days_left=10, premium_text="5 000", bucket=14,
        ),
        SimpleNamespace(
            policy_id=uuid4(), client_id=uuid4(), client_name="Другой", insurer_name="СК",
            product_name="ОСАГО", policy_number="2", end_date=date(2026, 12, 19),
            days_left=30, premium_text="6 000", bucket=30,
        ),
    ]
    return DailySummary(
        today=date(2026, 11, 19), overdue=overdue, today_tasks=[], renewals=renewals,
        stalled=[],
    )


def test_reminders_returns_overdue_tasks_and_14_day_renewals(monkeypatch):
    monkeypatch.setattr(api, "build_daily_summary", lambda session: _summary())
    response = TestClient(api.app).get("/api/reminders")
    assert response.status_code == 200
    payload = response.json()
    assert payload["counts"] == {"overdue": 1, "renewals": 1}
    assert payload["overdue"][0]["title"] == "Просроченная"
    assert payload["renewals"][0]["bucket"] == 14
    assert all(row["bucket"] == 14 for row in payload["renewals"])


def test_every_page_loads_the_reminders_script():
    pages = [
        path for path in (WEB / "templates").glob("*.html")
        if "theme.js" in path.read_text(encoding="utf-8")
    ]
    assert len(pages) >= 17
    for page in pages:
        assert "reminders.js') }}?v=20261217-1" in page.read_text(encoding="utf-8"), page.name


def test_reminders_script_is_safe_and_polls_the_feed():
    script = (WEB / "static" / "reminders.js").read_text(encoding="utf-8")
    for needle in (
        "Notification", "requestPermission", "/api/reminders", "localStorage",
        "setInterval", ".brand-subtitle", "reminder-bell", "notifyNew", "task:", "policy:",
    ):
        assert needle in script
    assert "sidebar-footer" not in script
    assert "innerHTML" not in script and "console." not in script


def test_sidebar_has_no_local_label_and_no_reminders_button():
    for page in (WEB / "templates").glob("*.html"):
        text = page.read_text(encoding="utf-8")
        assert "<span>Локальная CRM</span>" not in text, page.name
        assert "reminders-open" not in text, page.name


def test_api_answers_are_not_cached(monkeypatch):
    monkeypatch.setattr(api, "build_daily_summary", lambda session: _summary())
    response = TestClient(api.app).get("/api/reminders")
    assert response.headers.get("cache-control") == "no-store"
