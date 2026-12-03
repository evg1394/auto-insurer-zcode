"""«Сводка дня»: counts, plain text, payload, page and the automation endpoint."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.services import daily_summary
from auto_insurer.services.daily_summary import DailySummary

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _task(due, title="Позвонить", client="Иванов"):
    return {
        "id": uuid4(), "title": title, "client_name": client, "due_date": due,
        "request_id": uuid4(), "client_id": uuid4(), "status": "open",
    }


def _renewal(bucket, days_left, client="Иванов"):
    return SimpleNamespace(
        policy_id=uuid4(), client_id=uuid4(), client_name=client,
        insurer_name="Согласие", product_name="КАСКО", policy_number="K-1",
        end_date=date(2026, 11, 29), days_left=days_left, premium_text="42 000,00",
        bucket=bucket,
    )


def _summary():
    return DailySummary(
        today=date(2026, 11, 19),
        overdue=[_task(date(2026, 11, 17), "Просроченная")],
        today_tasks=[_task(date(2026, 11, 19), "Сегодняшняя")],
        renewals=[_renewal(14, 10), _renewal(60, 46)],
        stalled=[{
            "id": uuid4(), "title": "КАСКО — Иванов", "client_name": "Иванов",
            "status": "calculating", "status_label": "На расчёте", "days": 7,
        }],
    )


def test_counts_and_plain_text():
    summary = _summary()
    assert summary.counts == {
        "overdue": 1, "today": 1, "renewals_14": 1, "renewals_30": 0,
        "renewals_60": 1, "stalled": 1,
    }
    text = summary.as_text()
    assert "Сводка на 19.11.2026" in text
    assert "Просрочено задач: 1" in text and "Задач на сегодня: 1" in text
    assert "до 14 дней — 1" in text and "до 60 — 1" in text
    assert "Заявок без движения больше 3 дней: 1" in text
    assert "— Просроченная (до 17.11.2026)" in text
    assert "— Согласие: Иванов, до 29.11.2026 (10 дн.)" in text


def test_payload_is_json_friendly():
    payload = _summary().as_payload()
    assert payload["today"] == "2026-11-19"
    assert payload["counts"]["overdue"] == 1
    assert isinstance(payload["overdue"][0]["id"], str)
    assert payload["overdue"][0]["due_date"] == "2026-11-17"
    assert payload["renewals"][0]["end_date"] == "2026-11-29"
    assert isinstance(payload["renewals"][0]["policy_id"], str)
    assert payload["stalled"][0]["status_label"] == "На расчёте"
    assert "Сводка на" in payload["text"]


def test_build_daily_summary_splits_tasks_and_reuses_renewals(monkeypatch):
    monkeypatch.setattr(
        daily_summary, "list_tasks",
        lambda session, statuses=None, limit=100: [
            _task(date(2026, 11, 18), "Вчера"),
            _task(date(2026, 11, 19), "Сегодня"),
            _task(date(2026, 11, 20), "Завтра"),
        ],
    )
    monkeypatch.setattr(
        daily_summary, "list_renewal_candidates",
        lambda session, today=None: [_renewal(30, 20)],
    )
    monkeypatch.setattr(daily_summary, "_stalled_requests", lambda session, today, days: [])
    summary = daily_summary.build_daily_summary(SimpleNamespace(), today=date(2026, 11, 19))
    assert [task["title"] for task in summary.overdue] == ["Вчера"]
    assert [task["title"] for task in summary.today_tasks] == ["Сегодня"]
    assert summary.renewal_counts == {14: 0, 30: 1, 60: 0}


def test_summary_page_renders(monkeypatch):
    monkeypatch.setattr(web, "build_daily_summary", lambda session: _summary())
    body = TestClient(api.app).get("/summary").text
    assert "Сводка дня" in body and "Просрочено (1)" in body and "На сегодня (1)" in body
    assert "Продления 60/30/14 (2)" in body and "Заявки без движения (1)" in body
    assert "Просроченная" in body and "Сегодняшняя" in body
    assert "Согласие" in body and "На расчёте" in body
    assert 'class="nav-item active" href="/summary"' in body
    assert "data-summary-copy" in body and "data-summary-text" in body
    assert "summary.js" in body


def test_daily_endpoint_requires_the_token(monkeypatch):
    monkeypatch.setattr(api.api_access_service, "verify_api_token", lambda session, token: False)
    assert TestClient(api.app).get("/api/automation/daily").status_code == 401

    monkeypatch.setattr(api.api_access_service, "verify_api_token", lambda session, token: True)
    monkeypatch.setattr(api, "build_daily_summary", lambda session: _summary())
    response = TestClient(api.app).get(
        "/api/automation/daily", headers={"Authorization": "Bearer secret"}
    )
    assert response.status_code == 200
    assert response.json()["counts"]["today"] == 1


def test_summary_link_is_in_every_sidebar():
    for path in TEMPLATES.glob("*.html"):
        if path.name == "request_modal.html" or path.name.startswith("print_"):
            continue
        text = path.read_text(encoding="utf-8")
        assert 'href="/summary"' in text, path.name
    home = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    assert '<a class="nav-item" href="/summary">Сводка дня</a>' in home


def test_summary_copy_script():
    script = (STATIC / "summary.js").read_text(encoding="utf-8")
    assert "data-summary-copy" in script and "data-summary-text" in script
    assert "navigator.clipboard" in script and "execCommand('copy')" in script
    assert "Сводка скопирована" in script


def test_summary_cards_sit_in_two_tight_columns():
    """Each column is a stack: no empty gap under a short card while a tall one sits opposite."""
    page = (ROOT / "src/auto_insurer/web/templates/summary.html").read_text(encoding="utf-8")
    assert page.count('<div class="summary-column">') == 2
    column_one = page.index('<div class="summary-column">')
    column_two = page.index('<div class="summary-column">', column_one + 1)
    order = {
        key: page.index(f'id="{key}"')
        for key in ("summary-overdue", "summary-stalled", "summary-today", "summary-renewals")
    }
    assert column_one < order["summary-overdue"] < order["summary-stalled"] < column_two
    assert column_two < order["summary-today"] < order["summary-renewals"]

    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ".summary-page .summary-column { display: flex; flex-direction: column;" in css
    assert ".summary-page .summary-columns { display: grid; grid-template-columns: 1.4fr 1fr;" in css
