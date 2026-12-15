from datetime import date
from types import SimpleNamespace

from auto_insurer.models import Task
from auto_insurer.services import tasks
from auto_insurer.services.tasks import complete_task


class FakeSession:
    """Tiny in-memory stand-in: stores added tasks and answers the duplicate lookup."""

    def __init__(self, task):
        self.task, self.added = task, []

    def get(self, _model, _id):
        return self.task

    def scalar(self, _statement):
        for candidate in self.added:
            if candidate.status in (None, "open"):
                return candidate
        return None

    def add(self, obj):
        if not isinstance(obj, Task):
            return
        obj.status = obj.status or "open"
        obj.created_at = obj.updated_at = None
        obj.completed_at = None
        self.added.append(obj)

    def commit(self):
        pass

    def refresh(self, _obj):
        pass


def _annual_task(**overrides):
    values = {
        "id": "t1", "client_id": "c1", "request_id": "r1", "policy_id": None,
        "title": "Продление ОСАГО", "description": None,
        "task_type": "renewal", "status": "open", "start_date": date(2026, 10, 1), "due_date": date(2026, 10, 31),
        "base_start_date": date(2026, 10, 1), "base_due_date": date(2026, 10, 31),
        "recurrence": "annually", "recurrence_years": 1, "schedule_manually_edited": False,
        "completed_at": None, "created_at": None, "updated_at": None,
        "client": SimpleNamespace(last_name="Иванов", first_name="Пётр", middle_name=None),
        "request": SimpleNamespace(title="ОСАГО"),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_completing_an_annual_task_creates_one_follow_up_linked_to_the_same_request():
    session = FakeSession(_annual_task())
    done, follow_up, needs_confirmation, _ = complete_task(session, "t1")
    assert done["status"] == "completed" and needs_confirmation is False
    assert follow_up["request_id"] == "r1" and follow_up["start_date"] == date(2027, 10, 1)
    assert len(session.added) == 1


def test_double_click_does_not_create_a_second_follow_up():
    session = FakeSession(_annual_task())
    first = complete_task(session, "t1")[1]
    done_again, follow_up_again, _, _ = complete_task(session, "t1")
    assert len(session.added) == 1
    assert follow_up_again is None
    assert done_again["status"] == "completed"


def test_manually_edited_task_asks_for_confirmation_then_creates_exactly_one_follow_up():
    session = FakeSession(_annual_task(schedule_manually_edited=True))
    _, follow_up, needs_confirmation, message = complete_task(session, "t1")
    assert follow_up is None and needs_confirmation is True and message
    assert session.added == []
    complete_task(session, "t1", create_next=True, next_mode="original")
    complete_task(session, "t1", create_next=True, next_mode="original")
    assert len(session.added) == 1


def test_non_recurring_task_creates_no_follow_up():
    session = FakeSession(_annual_task(recurrence="none"))
    done, follow_up, needs_confirmation, _ = complete_task(session, "t1")
    assert done["status"] == "completed" and follow_up is None and needs_confirmation is False
    assert session.added == []


def test_duplicate_guard_is_part_of_the_service():
    import inspect

    assert "Task.status.in_((\"open\", \"in_progress\"))" in inspect.getsource(tasks.create_next_task_from_current)
