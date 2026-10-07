from uuid import uuid4

from auto_insurer.models import InsuranceRequest, Task
from auto_insurer.schemas import TaskCreate


def test_task_has_optional_request_link():
    assert "request_id" in Task.__table__.columns
    foreign_keys = {
        fk.target_fullname: fk.ondelete
        for fk in Task.__table__.columns.request_id.foreign_keys
    }
    assert foreign_keys["requests.id"] == "SET NULL"


def test_task_schema_exposes_request_id():
    request_id = uuid4()
    task = TaskCreate(
        request_id=request_id,
        title="Подготовить предложение",
        start_date="2026-10-07",
        due_date="2026-10-07",
    )
    assert task.request_id == request_id


def test_request_exposes_tasks_relationship():
    assert hasattr(InsuranceRequest, "tasks")
    assert hasattr(Task, "request")
