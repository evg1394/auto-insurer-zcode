"""The «Задачи» page: the whole task notebook instead of the dashboard anchor."""
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from auto_insurer import api, web
from auto_insurer.services import task_directory as task_directory_service
from auto_insurer.services.task_directory import (
    GanttBar,
    GanttBoard,
    GanttBucket,
    GanttLink,
    TaskBoard,
    TaskColumn,
    TaskDirectory,
    TaskFilter,
    TaskRow,
    task_board,
    task_directory,
    task_gantt,
)
from auto_insurer.services.tasks import _client_name, list_tasks, reschedule_task, task_counts

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
TEMPLATES = WEB / "templates"


class _Result:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, tasks=(), counts=()):
        self._tasks = list(tasks)
        self._counts = list(counts)
        self.sql = []
        self._scalar_index = 0

    def _compile(self, statement):
        self.sql.append(str(statement.compile(dialect=postgresql.dialect())))

    def scalars(self, statement):
        self._compile(statement)
        if "task_dependencies" in str(statement) or "FROM requests" in str(statement):
            return _Result([])
        return _Result(self._tasks)

    def execute(self, statement):
        self._compile(statement)
        return _Result([])

    def scalar(self, statement):
        self._compile(statement)
        value = self._counts[self._scalar_index]
        self._scalar_index += 1
        return value


def _task_dict(**overrides):
    values = {
        "id": uuid4(),
        "client_id": uuid4(),
        "client_name": "Иванов Иван",
        "request_id": uuid4(),
        "request_title": "ОСАГО Toyota",
        "title": "Продлить ОСАГО",
        "description": None,
        "status": "open",
        "task_type": "renewal",
        "start_date": date(2026, 11, 1),
        "due_date": date(2026, 11, 18),
        "recurrence": "annually",
    }
    values.update(overrides)
    return values


def test_task_filter_defaults_and_rejects_unknown_values():
    filters = TaskFilter.from_query()
    assert filters.status == "active" and filters.period == "all" and filters.task_type == ""

    parsed = TaskFilter.from_query(
        q="  ОСАГО   Иванов ", status="completed", period="week", task_type="renewal"
    )
    assert parsed.q == "ОСАГО Иванов"
    assert parsed.status == "completed" and parsed.period == "week" and parsed.task_type == "renewal"

    fallback = TaskFilter.from_query(status="nope", period="soon", task_type="nope")
    assert fallback.status == "active" and fallback.period == "all" and fallback.task_type == ""


def test_task_row_labels_days_and_links():
    row = TaskRow(**_task_dict(status="open", due_date=date(2026, 11, 16)), days_left=-2)
    assert row.status_label == "Новая"
    assert row.type_label == "Продление"
    assert row.is_overdue and not row.is_today
    assert row.days_text == "просрочено на 2 дн."
    assert row.recurrence_label == " · ежегодно"
    assert row.client_url == f"/clients?open={row.client_id}"
    assert row.request_url == f"/requests/{row.request_id}"


def test_completed_task_is_not_overdue_and_has_no_request_link_without_client():
    row = TaskRow(
        **_task_dict(status="completed", recurrence="none", client_id=None, request_id=uuid4()),
        days_left=-5,
    )
    assert not row.is_overdue
    assert row.client_url is None and row.request_url is None
    assert row.recurrence_label == ""


def test_organization_client_is_shown_by_company_name():
    client = SimpleNamespace(
        client_type="organization", organization_name="ООО «Ромашка»",
        last_name=None, first_name=None, middle_name=None,
    )
    assert _client_name(client) == "ООО «Ромашка»"
    person = SimpleNamespace(
        client_type="person", organization_name=None,
        last_name="Иванов", first_name="Иван", middle_name=None,
    )
    assert _client_name(person) == "Иванов Иван"


def _model_task(**overrides):
    values = {
        "id": uuid4(), "client_id": None, "client": None, "request_id": None, "request": None,
        "title": "Позвонить", "description": None, "status": "open", "task_type": "general",
        "start_date": date(2026, 11, 1), "due_date": date(2026, 11, 18),
        "recurrence": "none", "recurrence_years": 1, "schedule_manually_edited": False,
        "completed_at": None, "created_at": None, "updated_at": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_task_query_applies_status_type_dates_and_search_joins():
    session = FakeSession(tasks=[_model_task()])
    list_tasks(
        session, status="open", task_type="renewal",
        due_from=date(2026, 11, 1), due_to=date(2026, 11, 30), query="иванов",
    )
    sql = session.sql[0]
    assert "LEFT OUTER JOIN clients" in sql
    assert "LEFT OUTER JOIN requests" in sql
    assert "tasks.title ILIKE" in sql
    assert "clients.last_name ILIKE" in sql
    assert "tasks.status =" in sql
    assert "tasks.task_type =" in sql
    assert "tasks.due_date >=" in sql
    assert "tasks.due_date <=" in sql


def test_active_filter_covers_new_and_in_progress():
    session = FakeSession(tasks=[_model_task()])
    list_tasks(session, statuses=["open", "in_progress"])
    assert "tasks.status IN" in session.sql[0]


class _ScheduleSession:
    def __init__(self, task):
        self.task = task
        self.committed = 0

    def get(self, model, identity):
        return self.task

    def scalars(self, statement):
        return _Result([])

    def commit(self):
        self.committed += 1

    def refresh(self, task):
        pass


def test_reschedule_task_changes_only_the_dates_and_marks_manual():
    task = _model_task(status="in_progress")
    session = _ScheduleSession(task)
    result = reschedule_task(session, task.id, date(2026, 12, 1), date(2026, 12, 10))
    assert result["start_date"] == date(2026, 12, 1)
    assert result["due_date"] == date(2026, 12, 10)
    assert task.schedule_manually_edited is True
    assert session.committed == 1


def test_reschedule_task_with_unchanged_dates_keeps_auto_scheduling():
    task = _model_task(status="open", start_date=date(2026, 12, 1), due_date=date(2026, 12, 10))
    reschedule_task(_ScheduleSession(task), task.id, date(2026, 12, 1), date(2026, 12, 10))
    assert task.schedule_manually_edited is False


def test_reschedule_task_rejects_a_reversed_window():
    task = _model_task(status="open")
    with pytest.raises(ValueError):
        reschedule_task(_ScheduleSession(task), task.id, date(2026, 12, 10), date(2026, 12, 1))


def test_task_counts_compares_against_today():
    session = FakeSession(counts=[10, 6, 2, 4, 3, 0, 1, 3])
    counts = task_counts(session, today=date(2026, 11, 18))
    assert counts == {
        "total": 10, "active": 6, "new": 2, "in_progress": 4, "completed": 3,
        "overdue": 0, "today": 1, "week": 3,
    }
    assert "tasks.due_date <" in session.sql[5]
    assert "tasks.due_date =" in session.sql[6]


def test_task_directory_maps_rows_and_counts(monkeypatch):
    tasks = [
        _task_dict(status="open", due_date=date(2026, 11, 16)),
        _task_dict(status="completed", due_date=date(2026, 11, 20)),
    ]
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    session = FakeSession(counts=[2, 1, 1, 0, 1, 1, 0, 1])
    directory = task_directory(session, TaskFilter(status="all"), today=date(2026, 11, 18))
    assert directory.shown == 2
    assert directory.counts["overdue"] == 1
    assert directory.rows[0].days_left == -2
    assert directory.rows[1].status_label == "Выполнена"
    assert "tasks.status =" not in session.sql[0]  # the total count is not filtered by status


def _payload(rows=None):
    rows = rows or [
        TaskRow(
            **_task_dict(status="open", due_date=date(2026, 11, 16)),
            days_left=-2,
        )
    ]
    return TaskDirectory(
        rows=rows,
        filter=TaskFilter(),
        counts={"total": 5, "active": 3, "new": 1, "in_progress": 2, "completed": 2, "overdue": 1, "today": 1, "week": 1},
        shown=len(rows),
        today=date(2026, 11, 18),
    )


def _board(rows=None):
    rows = rows or [
        TaskRow(**_task_dict(status="open", due_date=date(2026, 11, 16)), days_left=-2)
    ]
    grouped = {"open": [], "in_progress": [], "completed": []}
    for row in rows:
        grouped[row.status].append(row)
    return TaskBoard(
        columns=[
            TaskColumn(status=status, label=label, rows=grouped[status])
            for status, label in (("open", "Новые"), ("in_progress", "В работе"), ("completed", "Выполнено"))
        ],
        filter=TaskFilter(),
        counts={"total": 5, "active": 3, "new": 1, "in_progress": 2, "completed": 2, "overdue": 1, "today": 1, "week": 1},
        today=date(2026, 11, 18),
    )


def _gantt(rows=None):
    row = (rows or [TaskRow(
        **_task_dict(status="in_progress", due_date=date(2026, 11, 26)), days_left=3
    )])[0]
    return GanttBoard(
        bars=[GanttBar(row=row, start=8, span=14)],
        buckets=[
            GanttBucket("16.11", 7), GanttBucket("23.11", 7),
            GanttBucket("30.11", 7, today=True), GanttBucket("07.12", 7),
        ],
        total_days=28,
        window_start=date(2026, 11, 16),
        window_end=date(2026, 12, 13),
        scale="week",
        filter=TaskFilter(),
        counts={"total": 1, "active": 1, "new": 0, "in_progress": 1, "completed": 0, "overdue": 0, "today": 0, "week": 0},
        today=date(2026, 12, 2),
        prev_anchor=date(2026, 8, 24),
        next_anchor=date(2027, 2, 8),
        links=[GanttLink(from_id=uuid4(), to_id=uuid4())],
    )


def test_tasks_page_renders_rows_filters_metrics_and_actions(monkeypatch):
    monkeypatch.setattr(web, "task_directory", lambda session, filters: _payload())
    response = TestClient(api.app).get("/tasks?period=week&status=open")
    assert response.status_code == 200
    body = response.text
    assert "Продлить ОСАГО" in body and "Иванов Иван" in body
    assert 'class="button button-primary task-start"' in body
    assert 'class="button button-secondary task-cancel"' in body
    assert 'class="nav-item active" href="/tasks"' in body
    assert 'action="/tasks"' in body and 'value="week" selected' in body
    assert 'href="/tasks?period=overdue"' in body and 'href="/tasks?status=completed"' in body
    assert "/static/task-ui.js" in body


def test_completed_tasks_have_no_complete_button(monkeypatch):
    row = TaskRow(
        **_task_dict(status="completed", due_date=date(2026, 11, 10)),
        days_left=-8,
    )
    payload = _payload([row])
    payload.counts = {"total": 1, "active": 0, "new": 0, "in_progress": 0, "completed": 1, "overdue": 0, "today": 0, "week": 0}
    monkeypatch.setattr(web, "task_directory", lambda session, filters: payload)
    body = TestClient(api.app).get("/tasks?status=completed").text
    assert "Продлить ОСАГО" in body
    assert "task-complete" not in body and "task-start" not in body and "task-cancel" not in body
    assert "Выполнена" in body


def test_task_board_groups_rows_by_status(monkeypatch):
    tasks = [
        _task_dict(status="open"), _task_dict(status="open"),
        _task_dict(status="in_progress"), _task_dict(status="completed"),
    ]
    captured = {}

    def fake_list(session, **kwargs):
        captured.update(kwargs)
        return tasks

    monkeypatch.setattr(task_directory_service, "list_tasks", fake_list)
    session = FakeSession(counts=[4, 3, 2, 1, 1, 1, 0, 0])
    board = task_board(session, TaskFilter(status="completed", period="week"), today=date(2026, 11, 18))
    assert [column.status for column in board.columns] == ["open", "in_progress", "completed"]
    assert [len(column.rows) for column in board.columns] == [2, 1, 1]
    # the status filter is replaced by the columns themselves
    assert captured["statuses"] == ["open", "in_progress", "completed"]


def test_task_list_includes_policy_issues_as_tasks(tmp_path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from auto_insurer.db import Base
    from auto_insurer.models import Client, InsuranceRequest

    engine = create_engine(f"sqlite:///{tmp_path / 'tasks.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        client = Client(client_type="person", last_name="Иванов", first_name="Иван")
        session.add(client)
        session.flush()
        request = InsuranceRequest(
            client_id=client.id, insurance_type="osago", status="calculating",
            title="ОСАГО — Иванов Иван", start_date=date(2026, 11, 20),
            end_date=date(2027, 11, 19), created_at=datetime(2026, 11, 10, 12, 0, tzinfo=UTC),
        )
        session.add(request)
        session.commit()
        directory = task_directory(session, TaskFilter(status="all"), today=date(2026, 11, 18))
        policy_rows = [row for row in directory.rows if row.is_policy]
        assert len(policy_rows) == 1
        row = policy_rows[0]
        assert row.title == "ОСАГО — Иванов Иван"
        assert row.type_label == "Оформление полиса · ОСАГО"
        assert row.status_label == "Расчёт"
        assert row.policy_url == f"/requests/{request.id}"

        only_policy = task_directory(
            session, TaskFilter(status="all", task_type="policy"), today=date(2026, 11, 18)
        )
        assert only_policy.rows and all(item.is_policy for item in only_policy.rows)
        assert only_policy.counts["active"] == 1
        gantt = task_gantt(session, TaskFilter(), scale="week", today=date(2026, 11, 18))
        assert any(bar.row.is_policy for bar in gantt.bars)
        from auto_insurer.services.task_calendar import calendar_overview

        calendar = calendar_overview(session, month="2026-11", today=date(2026, 11, 18))
        assert calendar.task_count == 1


def test_tasks_page_links_the_stage_board_and_creates_policy_tasks():
    page = (TEMPLATES / "tasks.html").read_text(encoding="utf-8")
    assert 'href="/pipeline"' in page and "Доска по этапам" in page
    assert "new-policy-task-button" in page and "request_modal.html" in page
    assert "request-ui.js" in page
    for path in TEMPLATES.glob("*.html"):
        assert "Воронка" not in path.read_text(encoding="utf-8"), path.name


def test_tasks_page_renders_the_kanban_board(monkeypatch):
    rows = [
        TaskRow(**_task_dict(status="open", due_date=date(2026, 11, 16)), days_left=-2),
        TaskRow(**_task_dict(status="in_progress", due_date=date(2026, 11, 19)), days_left=1),
        TaskRow(**_task_dict(status="completed", due_date=date(2026, 11, 10)), days_left=-8),
    ]
    monkeypatch.setattr(web, "task_board", lambda session, filters: _board(rows))
    body = TestClient(api.app).get("/tasks?view=kanban&period=week").text
    assert 'data-task-board' in body
    for status in ("open", "in_progress", "completed"):
        assert f'data-board-status="{status}"' in body
    assert "Новые" in body and "В работе" in body and "Выполнено" in body
    assert 'class="task-item task-card"' in body
    assert 'draggable="true"' in body and 'draggable="false"' in body
    assert 'name="view" value="kanban"' in body
    assert ">Список</a>" in body
    assert 'name="status"' not in body  # the columns are the status filter
    assert "/static/tasks-board.js" in body


def test_tasks_page_has_a_kanban_switch(monkeypatch):
    monkeypatch.setattr(web, "task_directory", lambda session, filters: _payload())
    body = TestClient(api.app).get("/tasks?q=осаго").text
    assert ">Канбан</a>" in body
    assert "view=kanban" in body
    assert "task_type=" in body  # the switch keeps the current filters


def test_kanban_script_drags_a_task_to_the_next_status():
    script = (WEB / "static" / "tasks-board.js").read_text(encoding="utf-8")
    assert "/api/tasks/${id}/start" in script
    assert "/api/tasks/${id}/complete" in script
    assert "dragover" in script and "drop" in script
    assert "Сначала возьмите задачу в работу" in script


def test_task_gantt_places_bars_and_skips_tasks_outside_the_window(monkeypatch):
    tasks = [
        _task_dict(title="В работе", status="in_progress",
                   start_date=date(2026, 11, 16), due_date=date(2026, 12, 6)),
        _task_dict(title="Далеко", status="open",
                   start_date=date(2027, 6, 1), due_date=date(2027, 6, 10)),
    ]
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    session = FakeSession(counts=[2, 1, 1, 1, 0, 1, 0, 0])
    board = task_gantt(session, TaskFilter(), scale="week", today=date(2026, 12, 2))
    assert board.window_start == date(2026, 11, 16)
    assert board.total_days == 84
    assert len(board.buckets) == 12
    assert [bar.row.title for bar in board.bars] == ["В работе"]
    assert (board.bars[0].start, board.bars[0].span) == (1, 21)
    assert board.buckets[2].today is True
    assert board.prev_anchor == date(2026, 8, 24)
    assert board.next_anchor == date(2027, 2, 8)


def test_task_gantt_month_scale_uses_months():
    board = task_gantt(FakeSession(counts=[0] * 8), TaskFilter(), scale="month", today=date(2026, 12, 2))
    assert board.window_start == date(2026, 11, 1)
    assert [bucket.label for bucket in board.buckets] == [
        "11.2026", "12.2026", "01.2027", "02.2027", "03.2027", "04.2027",
    ]
    assert board.buckets[0].days == 30 and board.buckets[1].days == 31
    assert board.total_days == 181
    assert board.buckets[1].today is True
    assert board.bars == []


def test_task_gantt_in_progress_overdue_bar_stretches_to_today(monkeypatch):
    tasks = [
        _task_dict(title="В работе", status="in_progress",
                   start_date=date(2026, 11, 16), due_date=date(2026, 11, 20)),
    ]
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    board = task_gantt(FakeSession(counts=[1] * 8), TaskFilter(), scale="week", today=date(2026, 12, 2))
    bar = board.bars[0]
    assert bar.overrun is True
    assert (bar.start, bar.span) == (1, 17)  # 16.11 → 02.12 inclusive, in days


def test_task_gantt_completed_task_ends_on_actual_completion(monkeypatch):
    tasks = [
        _task_dict(title="Готово", status="completed",
                   start_date=date(2026, 11, 16), due_date=date(2026, 11, 20),
                   completed_at=datetime(2026, 11, 25, 12, 0)),
    ]
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    board = task_gantt(FakeSession(counts=[1] * 8), TaskFilter(), scale="week", today=date(2026, 12, 2))
    bar = board.bars[0]
    assert bar.end_date == date(2026, 11, 25)
    assert bar.overrun is True
    assert (bar.start, bar.span) == (1, 10)
    assert bar.tone == "completed"
    assert board.today_position is not None


def test_task_gantt_open_overdue_bar_grows_to_today(monkeypatch):
    tasks = [
        _task_dict(title="Открытая", status="open",
                   start_date=date(2026, 11, 16), due_date=date(2026, 11, 20)),
    ]
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    board = task_gantt(FakeSession(counts=[1] * 8), TaskFilter(), scale="week", today=date(2026, 12, 2))
    bar = board.bars[0]
    assert bar.overrun is True
    assert (bar.start, bar.span) == (1, 17)
    assert bar.tone == "overdue"


def test_task_gantt_includes_policy_tasks(monkeypatch):
    row = TaskRow(
        id=uuid4(), title="ОСАГО — Иванов", status="in_progress", task_type="policy",
        start_date=date(2026, 11, 16), due_date=date(2026, 11, 25), recurrence="none",
        client_id=uuid4(), client_name="Иванов", request_id=None, request_title=None,
        description=None, days_left=1, is_policy=True, status_label_override="Расчёт",
        policy_insurance_label="ОСАГО",
    )
    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        task_directory_service, "policy_rows", lambda session, filters, reference: [row]
    )
    board = task_gantt(FakeSession(counts=[0] * 8), TaskFilter(), today=date(2026, 11, 24))
    assert [bar.row.title for bar in board.bars] == ["ОСАГО — Иванов"]
    bar = board.bars[0]
    assert bar.row.is_policy
    assert (bar.start, bar.span) == (8, 10)
    assert bar.end_date == date(2026, 11, 25)


def test_task_gantt_status_filter_limits_the_list(monkeypatch):
    captured = {}

    def fake_list(session, **kwargs):
        captured.update(kwargs)
        return []

    monkeypatch.setattr(task_directory_service, "list_tasks", fake_list)
    task_gantt(FakeSession(counts=[0] * 8), TaskFilter(), gstatus="open")
    assert captured["statuses"] == ["open"]
    task_gantt(FakeSession(counts=[0] * 8), TaskFilter(), gstatus="all")
    assert captured["statuses"] is None


def test_task_gantt_collects_dependency_links(monkeypatch):
    tasks = [_task_dict(title="A", status="open"), _task_dict(title="B", status="open")]
    captured = {}

    def fake_links(session, ids):
        captured["ids"] = list(ids)
        return [(ids[0], ids[1])]

    monkeypatch.setattr(task_directory_service, "list_tasks", lambda *args, **kwargs: tasks)
    monkeypatch.setattr(task_directory_service, "dependency_links", fake_links)
    board = task_gantt(FakeSession(counts=[0] * 8), TaskFilter(), today=date(2026, 12, 2))
    assert len(board.links) == 1
    assert board.links[0].from_id == board.bars[0].row.id
    assert captured["ids"] == [bar.row.id for bar in board.bars]


def test_tasks_page_renders_the_gantt(monkeypatch):
    monkeypatch.setattr(web, "task_gantt", lambda session, filters, scale, anchor, gstatus: _gantt())
    body = TestClient(api.app).get("/tasks?view=gantt&scale=week").text
    assert "data-gantt" in body and "data-total-days=\"28\"" in body
    assert "gantt-track" in body and "gantt-table" not in body
    assert "gantt-bucket" in body and "data-days=\"7\"" in body
    assert "Дни" in body and "Недели" in body and "Месяцы" in body
    assert "← Раньше" in body and "Позже →" in body
    assert 'class="gantt-bar"' in body and 'data-tone="in_progress"' in body
    assert "data-start-day=" in body and "data-span-days=" in body
    assert "data-start-date=" in body and "data-effective-due=" in body and "gantt-handle" in body
    assert 'name="gstatus"' in body and "Все" in body and "Закрытые" in body
    assert "Нажмите на полоску" in body
    assert "data-gantt-link" in body and "Связать" in body
    assert "gantt-arrows" in body and "gantt-link-data" in body
    assert "data-from=" in body and "data-to=" in body
    assert ">Список</a>" in body and ">Гант</span>" in body
    assert "/static/tasks-gantt.js" in body


def test_tasks_page_renders_policy_bar_with_a_menu(monkeypatch):
    row = TaskRow(
        **(
            _task_dict(
                status="in_progress", task_type="policy", request_id=None,
                title="ОСАГО — Иванов Иван",
            )
        ),
        days_left=1,
        is_policy=True,
        status_label_override="Расчёт",
        policy_insurance_label="ОСАГО",
    )
    monkeypatch.setattr(
        web, "task_gantt", lambda session, filters, scale, anchor, gstatus: _gantt([row])
    )
    body = TestClient(api.app).get("/tasks?view=gantt&scale=week").text
    assert 'class="gantt-bar gantt-bar-policy"' in body
    assert 'data-policy="1"' in body and 'data-href="/requests/' in body
    assert 'href="/requests/' in body


def test_gantt_script_has_actions_and_dragging():
    script = (WEB / "static" / "tasks-gantt.js").read_text(encoding="utf-8")
    assert "openMenu" in script
    assert "dataset.policy" in script and "open-policy" in script
    assert "/api/tasks/${id}/${action}" in script
    assert "/schedule" in script
    assert "pointerdown" in script and "pointermove" in script
    assert "Начать" in script and "Завершить" in script
    # dragging changes dates by whole days on every scale
    assert "deltaDays" in script and "dayWidth" in script and "addDays" in script
    assert "initGeometry" in script
    # dependencies: link mode and arrows
    assert "pickLink" in script and "drawArrows" in script
    assert "marker-end" not in script and "gantt-arrowhead" not in script
    assert "/dependencies" in script and "depends_on_ids" in script
    assert "Выберите задачу предшественника" in script
    assert "Выберите зависимую задачу" in script
    assert "['Связать', 'link'" in script
    assert "Отменить связь" in script and "unlink|" in script
    assert "dependents" in script and "readDependencies" in script
    assert "document.querySelector('[data-gantt-link]')" in script
    # the click that ends the opening gesture must not close the menu again
    assert "openedAt" in script
    assert "closest('.gantt-bar')" in script


def test_every_page_links_to_the_real_tasks_page():
    for template in sorted(TEMPLATES.glob("*.html")):
        if template.name == "request_modal.html" or template.name.startswith("print_"):
            continue
        page = template.read_text(encoding="utf-8")
        assert 'href="/tasks"' in page, f"{template.name} has no tasks link"
        assert 'href="#tasks"' not in page and 'href="/#tasks"' not in page


def test_dashboard_keeps_the_day_overview():
    page = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    assert 'id="tasks"' in page  # the day's attention block stays
    assert "Требует внимания" in page and "На сегодня — задачи" in page and "Следующие 7 дней" in page
    assert "task-ui.js" in page  # explicit include; render_page no longer injects it


def test_dashboard_task_rows_carry_status_and_one_click_actions():
    page = (TEMPLATES / "index.html").read_text(encoding="utf-8")
    assert 'data-status="{{ task.status }}"' in page
    assert "task-start" in page and "task-cancel" in page and "task-complete" in page
    assert "const status=item.dataset.status||'open'" in page
    assert "status==='open'&&start<=today" in page


def test_gantt_header_dates_have_a_left_border_and_left_alignment():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    start = css.index(".gantt-bucket {")
    rule = css[start:css.index("}", start)]
    assert "border-left: 1px solid var(--border)" in rule
    assert "text-align: left" in rule
    assert ".gantt-bucket:first-child" not in css


def test_tasks_page_has_no_external_scripts_and_current_assets():
    page = (TEMPLATES / "tasks.html").read_text(encoding="utf-8")
    assert "http://" not in page and "https://" not in page
    assert "app.css') }}?v=20261219-1" in page
    assert "/theme.js" in page and "/shutdown.js" in page
    assert "tasks-board.js" in page
    assert "tasks-gantt.js') }}?v=20261217-2" in page
    assert "????" not in page


def test_task_dialog_subtitle_matches_the_current_status():
    script = (WEB / "static" / "task-ui.js").read_text(encoding="utf-8")
    assert "Задача в работе" in script
    assert "Открытая задача" in script
    assert "Задача выполнена" in script and "Задача снята" in script


def test_task_edit_form_exposes_the_manual_schedule_flag():
    script = (WEB / "static" / "task-ui.js").read_text(encoding="utf-8")
    assert 'name="schedule_manually_edited"' in script
    assert "schedule_manually_edited:Boolean(form.elements.schedule_manually_edited.checked)" in script


def test_task_ui_asset_is_versioned_everywhere():
    for name in ("clients.html", "request_page.html", "index.html", "pipeline.html", "tasks.html"):
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "task-ui.js') }}?v=20261217-2" in page, name
    api = (ROOT / "src/auto_insurer/web.py").read_text(encoding="utf-8")
    assert "task-ui.js" not in api  # render_page no longer injects it
