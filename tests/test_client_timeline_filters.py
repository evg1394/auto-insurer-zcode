"""Timeline filters on the Customer 360° page."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.services.client_360 import (
    TIMELINE_FILTERS,
    TIMELINE_GROUPS,
    TimelineEvent,
)

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _overview():
    return SimpleNamespace(
        name="Иванов Иван Петрович", client=SimpleNamespace(id=uuid4()),
        client_type_label="Физическое лицо", primary_phone=None, whatsapp_url=None,
        edit_url="/clients?open=1&edit=1", contacts=[], active_policies_count=0,
        premium_text="0,00", commission_text="0,00", open_tasks_count=0, addresses=[],
        licenses=[], vehicles=[], documents=[], document_labels={}, policies_active=[],
        policies_archive=[], next_step=None, next_step_days=None, requests=[],
        coverage=[], quotes=[], notes=[],
        timeline=[
            TimelineEvent(date(2026, 11, 19), "note", "Заметка", "Перезвонить"),
            TimelineEvent(date(2026, 11, 18), "policy", "Полис", "Согласие · КАСКО"),
            TimelineEvent(date(2026, 11, 17), "message", "Сообщение", "WhatsApp: текст"),
            TimelineEvent(date(2026, 11, 16), "task", "Задача", "Заявка: КАСКО"),
        ],
    )


def test_every_timeline_kind_has_a_filter_group():
    for kind in ("request", "status", "quote", "policy", "task", "document", "note", "message"):
        assert kind in TIMELINE_GROUPS, kind
    codes = [code for code, _ in TIMELINE_FILTERS]
    assert codes[0] == "all"
    assert set(codes) - {"all"} == set(TIMELINE_GROUPS.values())


def test_page_renders_filters_and_grouped_events(monkeypatch):
    overview = _overview()
    monkeypatch.setattr(web, "client_overview", lambda session, client_id: overview)
    body = TestClient(api.app).get(f"/clients/{overview.client.id}").text
    for label in ("Все", "Заявки", "Полисы", "Задачи", "Документы", "Заметки", "Сообщения"):
        assert f">{label}</button>" in body, label
    assert 'data-timeline-filter="all"' in body
    assert 'data-timeline-filter="note"' in body
    for group in ("note", "policy", "message", "task"):
        assert f'data-timeline-group="{group}"' in body, group
    assert "data-timeline-empty" in body and "client-timeline.js" in body


def test_timeline_filter_script_toggles_events():
    script = (STATIC / "client-timeline.js").read_text(encoding="utf-8")
    assert "data-timeline-filter" in script
    assert "data-timeline-group" in script
    assert "item.hidden = !show" in script
    assert "is-active" in script
    assert "Событий этого типа нет" in (TEMPLATES / "client_360.html").read_text(encoding="utf-8")


def test_client_card_asset_versions_are_current():
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "app.css') }}?v=20261207-17" in page
    assert "client-timeline.js') }}?v=20261119-1" in page
