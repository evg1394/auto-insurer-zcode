"""Starting and dismissing a task through the API."""
from datetime import date, datetime
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import InsuranceRequest, Task
from auto_insurer.services.tasks import start_task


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


def test_dismiss_endpoint_cancels_the_task(monkeypatch):
    payload = {
        "id": str(uuid4()), "client_id": None, "client_name": None, "request_id": None,
        "request_title": None, "title": "Позвонить клиенту", "description": None,
        "status": "cancelled", "task_type": "general", "start_date": "2026-11-18",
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


def test_starting_the_task_does_not_move_the_request_stage_by_itself():
    request = SimpleNamespace(id=uuid4(), client_id=uuid4(), title="ОСАГО", status="draft")
    client = SimpleNamespace(client_type="person", organization_name=None,
                             last_name="Иванов", first_name="Иван", middle_name=None)
    task = SimpleNamespace(
        id=uuid4(), client_id=request.client_id, client=client, request_id=request.id,
        request=request, title="Позвонить клиенту", description=None, status="open",
        task_type="general", start_date=date(2026, 11, 18), due_date=date(2026, 11, 19),
        recurrence="none", recurrence_years=1, schedule_manually_edited=False,
        completed_at=None, created_at=None, updated_at=None,
    )
    session = StartSession(task, request)
    result = start_task(session, task.id)
    assert result["status"] == "in_progress"
    assert task.status == "in_progress"
    assert request.status == "draft"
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
    finally:
        api.app.dependency_overrides.clear()
