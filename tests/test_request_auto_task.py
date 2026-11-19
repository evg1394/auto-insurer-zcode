"""A new request gets one automatic «take it into work» task, and the request UI can close it in one click."""
import contextlib
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql
from sqlalchemy.exc import SQLAlchemyError

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import InsuranceRequest, Task
from auto_insurer.schemas import InsuranceRequestCreate
from auto_insurer.services import automation, requests
from auto_insurer.services.automation import (
    ensure_request_task,
    safe_ensure_request_task,
)
from auto_insurer.services.status_history import change_request_status
from auto_insurer.services.task_directory import TYPE_LABELS, TYPE_OPTIONS
from auto_insurer.services.tasks import start_task

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class FakeSession:
    def __init__(self, scalar_results=(), rowcount=1):
        self._scalars = list(scalar_results)
        self.added = []
        self.commits = 0
        self.statements = []
        self._rowcount = rowcount

    def scalar(self, statement):
        return self._scalars.pop(0)

    def add(self, entity):
        self.added.append(entity)

    def flush(self):
        pass

    def commit(self):
        self.commits += 1

    def execute(self, statement):
        self.statements.append(str(statement.compile(dialect=postgresql.dialect())))
        return SimpleNamespace(rowcount=self._rowcount)


def _request(**overrides):
    values = {
        "id": uuid4(), "client_id": uuid4(), "title": "ОСАГО — Иванов Иван",
        "status": "draft", "insurance_type": "osago",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_request_task_is_created_once_with_the_next_day_deadline():
    request = _request()
    session = FakeSession(scalar_results=[None])
    task = ensure_request_task(session, request, today=date(2026, 11, 18))
    assert task is not None
    assert task.request_id == request.id and task.client_id == request.client_id
    assert task.task_type == "request" and task.status == "open"
    assert task.title == "Заявка: ОСАГО — Иванов Иван"
    assert task.start_date == date(2026, 11, 18)
    assert task.due_date == date(2026, 11, 19)
    assert task.base_due_date == task.due_date
    assert task.recurrence == "none"
    assert "автоматически" in task.description
    assert session.added == [task]


def test_second_request_task_is_not_created():
    session = FakeSession(scalar_results=[uuid4()])
    assert ensure_request_task(session, _request(), today=date(2026, 11, 18)) is None
    assert session.added == []


class NestedSession(FakeSession):
    def __init__(self, *args, scalar_error=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._scalar_error = scalar_error

    def begin_nested(self):
        return contextlib.nullcontext()

    def scalar(self, statement):
        if self._scalar_error is not None:
            raise self._scalar_error
        return super().scalar(statement)


def test_safe_request_task_saves_the_task_on_the_happy_path():
    session = NestedSession(scalar_results=[None])
    safe_ensure_request_task(session, _request(), today=date(2026, 11, 18))
    assert len(session.added) == 1 and session.added[0].task_type == "request"


def test_safe_request_task_swallows_database_errors():
    session = NestedSession(scalar_error=SQLAlchemyError("database is down"))
    safe_ensure_request_task(session, _request())
    assert session.added == []


def test_new_request_gets_the_automatic_task(monkeypatch):
    client_id = uuid4()
    client = SimpleNamespace(
        id=client_id, client_type="person", last_name="Иванов", first_name="Иван",
        middle_name=None, organization_name=None,
    )
    session = FakeSession(scalar_results=[client])
    calls = []
    monkeypatch.setattr(requests, "safe_ensure_request_task", lambda s, r: calls.append(r))
    monkeypatch.setattr(requests, "get_request", lambda s, request_id: "saved")
    result = requests.create_request(session, client_id, InsuranceRequestCreate(insurance_type="kasko"))
    assert result == "saved"
    assert len(calls) == 1 and calls[0].client_id == client_id
    assert session.commits == 2  # request first, then the task


def test_finished_request_closes_its_open_automatic_task():
    request = _request(status="awaiting_payment")
    session = FakeSession()
    assert change_request_status(session, request, "refused", "manual") is True
    assert request.status == "refused"
    sql = session.statements[0]
    assert "UPDATE tasks SET status=" in sql
    assert "tasks.task_type =" in sql
    assert "tasks.status IN" in sql


def test_non_terminal_status_keeps_the_task_open():
    request = _request(status="draft")
    session = FakeSession()
    assert change_request_status(session, request, "calculating", "manual") is True
    assert session.statements == []


def test_dismiss_endpoint_cancels_the_task(monkeypatch):
    payload = {
        "id": str(uuid4()), "client_id": None, "client_name": None, "request_id": None,
        "request_title": None, "title": "Взять в работу", "description": None,
        "status": "cancelled", "task_type": "request", "start_date": "2026-11-18",
        "due_date": "2026-11-19", "recurrence": "none", "recurrence_years": 1,
        "schedule_manually_edited": False, "completed_at": datetime.now().isoformat(),
        "created_at": datetime.now().isoformat(), "updated_at": datetime.now().isoformat(),
    }
    monkeypatch.setattr(api, "dismiss_task", lambda session, task_id: payload)
    api.app.dependency_overrides[get_session] = lambda: object()
    try:
        response = TestClient(api.app).post(f"/api/tasks/{payload['id']}/dismiss")
        assert response.status_code == 200
        assert response.json()["status"] == "cancelled"
        monkeypatch.setattr(api, "dismiss_task", lambda session, task_id: None)
        assert TestClient(api.app).post(f"/api/tasks/{payload['id']}/dismiss").status_code == 404
    finally:
        api.app.dependency_overrides.clear()


def test_request_ui_offers_done_and_dismiss_for_the_automatic_task():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    assert "Взять в работу" in script and "Отменить" in script
    assert "data-start-request-task" in script
    assert "data-cancel-request-task" in script
    assert "data-complete-request-task" in script
    assert "/start" in script and "/dismiss" in script
    assert "task.task_type==='request'" in script
    assert "data-new-request-task" not in script  # no more manual task-link step


def test_request_task_type_is_visible_in_the_tasks_page():
    assert TYPE_LABELS["request"] == "По заявке"
    assert ("request", "По заявке") in TYPE_OPTIONS
    task_ui = (STATIC / "task-ui.js").read_text(encoding="utf-8")
    assert "request:'По заявке'" in task_ui
    assert "Задача снята" in task_ui


def test_automation_keeps_the_request_task_constants():
    assert automation.REQUEST_TASK_TYPE == "request"
    assert "issued" in automation.TERMINAL_REQUEST_STATUSES


class StartSession:
    def __init__(self, task, request):
        self.task = task
        self.request = request
        self.added = []
        self.commits = 0

    def get(self, model, identifier):
        if model is InsuranceRequest:
            return self.request
        if model is Task:
            return self.task
        return None

    def add(self, entity):
        self.added.append(entity)

    def flush(self):
        pass

    def commit(self):
        self.commits += 1

    def refresh(self, entity):
        return None


def test_taking_a_request_task_into_work_moves_the_request_forward():
    request = SimpleNamespace(id=uuid4(), client_id=uuid4(), title="ОСАГО", status="draft")
    client = SimpleNamespace(client_type="person", organization_name=None,
                             last_name="Иванов", first_name="Иван", middle_name=None)
    task = SimpleNamespace(
        id=uuid4(), client_id=request.client_id, client=client, request_id=request.id,
        request=request, title="Взять в работу: ОСАГО", description=None, status="open",
        task_type="request", start_date=date(2026, 11, 18), due_date=date(2026, 11, 19),
        recurrence="none", recurrence_years=1, schedule_manually_edited=False,
        completed_at=None, created_at=None, updated_at=None,
    )
    session = StartSession(task, request)
    result = start_task(session, task.id)
    assert result["status"] == "in_progress"
    assert task.status == "in_progress"
    assert task.title == "Заявка: ОСАГО"  # the instruction in a legacy title is gone
    assert request.status == "calculating"
    assert session.commits == 1


def test_start_endpoint_returns_409_for_a_closed_task(monkeypatch):
    payload = {
        "id": str(uuid4()), "client_id": None, "client_name": None, "request_id": None,
        "request_title": None, "title": "Задача", "description": None,
        "status": "in_progress", "task_type": "general", "start_date": "2026-11-18",
        "due_date": "2026-11-19", "recurrence": "none", "recurrence_years": 1,
        "schedule_manually_edited": False, "completed_at": None,
        "created_at": datetime.now().isoformat(), "updated_at": datetime.now().isoformat(),
    }
    api.app.dependency_overrides[get_session] = lambda: object()
    try:
        monkeypatch.setattr(api, "start_task", lambda session, task_id: payload)
        assert TestClient(api.app).post(f"/api/tasks/{payload['id']}/start").status_code == 200

        def closed(session, task_id):
            raise ValueError("Эту задачу уже нельзя взять в работу: она закрыта.")

        monkeypatch.setattr(api, "start_task", closed)
        response = TestClient(api.app).post(f"/api/tasks/{payload['id']}/start")
        assert response.status_code == 409
        assert "нельзя взять" in response.json()["detail"]
    finally:
        api.app.dependency_overrides.clear()
