"""Month calendar of open tasks."""
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.services import task_calendar
from auto_insurer.services.task_calendar import (
    build_month_view,
    month_value,
    parse_month,
    shift_month,
)

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"
TODAY = date(2026, 11, 19)


def _task(due, title="Позвонить", status="open", request_id=None):
    return {
        "id": "t", "title": title, "due_date": due, "status": status,
        "task_type": "general", "client_name": "Иванов", "request_id": request_id,
    }


def test_month_parsing_and_shifting():
    assert parse_month("2026-11", today=TODAY) == date(2026, 11, 1)
    assert parse_month("bad", today=TODAY) == date(2026, 11, 1)
    assert parse_month(None, today=TODAY) == date(2026, 11, 1)
    assert shift_month(date(2026, 12, 1), 1) == date(2027, 1, 1)
    assert shift_month(date(2026, 1, 1), -1) == date(2025, 12, 1)
    assert month_value(date(2026, 11, 1)) == "2026-11"


def test_month_view_starts_on_monday_and_marks_the_month():
    view = build_month_view(date(2026, 11, 1), [], today=TODAY)
    assert view.month_label == "Ноябрь 2026"
    assert all(len(week) == 7 for week in view.weeks)
    assert view.weeks[0][0].day == date(2026, 10, 26)  # Monday before 1 November
    in_month = [cell for week in view.weeks for cell in week if cell.in_month]
    assert len(in_month) == 30
    today_cell = next(cell for week in view.weeks for cell in week if cell.day == TODAY)
    assert today_cell.is_today is True
    assert view.prev_month == "2026-10" and view.next_month == "2026-12"


def test_tasks_are_grouped_and_counted_only_inside_the_month():
    tasks = [
        _task(date(2026, 11, 19), "Сегодня"),
        _task(date(2026, 11, 19), "Ещё сегодня", status="in_progress"),
        _task(date(2026, 11, 3), "Начало месяца"),
        _task(date(2026, 10, 30), "Из прошлого месяца"),
    ]
    view = build_month_view(date(2026, 11, 1), tasks, today=TODAY)
    assert view.task_count == 3
    cell = next(c for week in view.weeks for c in week if c.day == date(2026, 11, 19))
    assert [task["title"] for task in cell.tasks] == ["Сегодня", "Ещё сегодня"]
    outside = next(c for week in view.weeks for c in week if c.day == date(2026, 10, 30))
    assert outside.in_month is False and len(outside.tasks) == 1


def test_calendar_overview_asks_only_for_the_visible_grid(monkeypatch):
    captured = {}

    def fake_list_tasks(session, **kwargs):
        captured.update(kwargs)
        return [_task(date(2026, 11, 19))]

    monkeypatch.setattr(task_calendar, "list_tasks", fake_list_tasks)
    view = task_calendar.calendar_overview(None, month="2026-11", today=TODAY)
    assert captured["due_from"] == date(2026, 10, 26)
    assert captured["due_to"] == date(2026, 12, 6)
    assert captured["statuses"] == ["open", "in_progress"]
    assert view.task_count == 1


def test_calendar_page_renders(monkeypatch):
    view = build_month_view(
        date(2026, 11, 1),
        [_task(date(2026, 11, 19), "Перезвонить Иванову", request_id="r1"),
         _task(date(2026, 11, 3), "Просроченная", status="open")],
        today=TODAY,
    )
    monkeypatch.setattr(web, "calendar_overview", lambda session, month=None: view)
    body = TestClient(api.app).get("/calendar?month=2026-11").text
    assert "Ноябрь 2026" in body and "Календарь задач" in body
    assert "Пн" in body and "Вс" in body
    assert "Перезвонить Иванову" in body
    assert "/calendar?month=2026-10" in body and "/calendar?month=2026-12" in body
    assert 'class="nav-item active" href="/calendar"' in body
    assert "app.css?v=20261219-1" in body


def test_every_page_links_to_the_calendar():
    for path in TEMPLATES.glob("*.html"):
        if path.name in {"calendar.html", "request_modal.html"} or path.name.startswith("print_"):
            continue
        text = path.read_text(encoding="utf-8")
        assert 'href="/calendar"' in text, path.name
    tasks_page = (TEMPLATES / "tasks.html").read_text(encoding="utf-8")
    assert '<a class="button button-secondary" href="/calendar">Календарь</a>' in tasks_page


def test_calendar_styles_exist():
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    for selector in (".calendar-grid", ".calendar-day", ".calendar-task.is-overdue",
                     ".calendar-day.is-today"):
        assert selector in css, selector


def test_calendar_task_links_open_the_task_card():
    page = (TEMPLATES / "calendar.html").read_text(encoding="utf-8")
    assert 'href="{{ task.url }}"' in page
    simple = build_month_view(date(2026, 11, 1), [_task(date(2026, 11, 19))], today=TODAY)
    simple_task = next(task for week in simple.weeks for cell in week for task in cell.tasks)
    assert simple_task["url"] == "/tasks?task=t"
    policy = dict(_task(date(2026, 11, 19), "ОСАГО — Иванов"), is_policy=True)
    policy_view = build_month_view(date(2026, 11, 1), [policy], today=TODAY)
    policy_task = next(task for week in policy_view.weeks for cell in week for task in cell.tasks)
    assert policy_task["url"] == "/requests/t"
    script = (STATIC / "task-ui.js").read_text(encoding="utf-8")
    assert "get('task')" in script and "openTaskDetails(taskParam)" in script


def test_calendar_overview_merges_policy_tasks(monkeypatch):
    from auto_insurer.services.task_directory import TaskRow

    row = TaskRow(
        id="p1", title="ОСАГО — Иванов", status="in_progress", task_type="policy",
        start_date=date(2026, 11, 10), due_date=date(2026, 11, 19), recurrence="none",
        client_id="c1", client_name="Иванов", request_id=None, request_title=None,
        description=None, days_left=0, is_policy=True, status_label_override="Расчёт",
        policy_insurance_label="ОСАГО",
    )
    monkeypatch.setattr(task_calendar, "list_tasks", lambda *args, **kwargs: [])
    monkeypatch.setattr(task_calendar, "policy_rows", lambda session, filters, reference: [row])
    view = task_calendar.calendar_overview(object(), month="2026-11", today=TODAY)
    assert view.task_count == 1
    cell = next(c for week in view.weeks for c in week if c.day == date(2026, 11, 19))
    assert cell.tasks[0]["title"] == "ОСАГО — Иванов"
    assert cell.tasks[0]["url"] == "/requests/p1"
