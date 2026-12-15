"""Renewal and policy tasks remember the policy they belong to; duplicate policy errors stay friendly."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.schemas import TaskCreate, TaskUpdate
from auto_insurer.services.tasks import create_task, update_task

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class FakeSession:
    def __init__(self, task=None):
        self.task, self.added = task, []

    def get(self, model, key):
        return self.task

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        pass

    def refresh(self, obj):
        pass


def _data(policy_id=None):
    return TaskCreate(
        title="Задача по полису", start_date=date(2026, 11, 19),
        due_date=date(2026, 11, 20), policy_id=policy_id,
    )


def _update(policy_id=None):
    return TaskUpdate(
        title="Задача", start_date=date(2026, 11, 19),
        due_date=date(2026, 11, 20), policy_id=policy_id,
    )


def test_task_schema_carries_the_policy_link():
    policy_id = uuid4()
    assert _data(policy_id).policy_id == policy_id
    assert _data().policy_id is None
    assert TaskUpdate(
        title="Задача", start_date=date(2026, 11, 19), due_date=date(2026, 11, 20),
        policy_id=policy_id,
    ).policy_id == policy_id


def test_task_update_accepts_in_progress_status():
    data = TaskUpdate(
        title="Задача", start_date=date(2026, 11, 19), due_date=date(2026, 11, 20),
        status="in_progress",
    )
    assert data.status == "in_progress"


def test_create_task_stores_the_policy_link():
    session = FakeSession()
    policy_id = uuid4()
    result = create_task(session, _data(policy_id))
    assert session.added[0].policy_id == policy_id
    assert result["policy_id"] == policy_id


def test_update_task_can_set_and_clear_the_policy_link():
    task = SimpleNamespace(
        id=uuid4(), client_id=None, request_id=None, policy_id=None, client=None, request=None,
        title="Задача", description=None, task_type="general", start_date=date(2026, 11, 19),
        due_date=date(2026, 11, 20), recurrence="none", recurrence_years=1,
        schedule_manually_edited=False, status="open", completed_at=None,
        created_at=None, updated_at=None,
    )
    session = FakeSession(task)
    policy_id = uuid4()
    updated = update_task(session, task.id, _update(policy_id))
    assert task.policy_id == policy_id and updated["policy_id"] == policy_id
    update_task(session, task.id, _update(None))
    assert task.policy_id is None


def test_update_task_keeps_policy_link_when_not_sent():
    policy_id = uuid4()
    task = SimpleNamespace(
        id=uuid4(), client_id=None, request_id=None, policy_id=policy_id, client=None, request=None,
        title="Задача", description=None, task_type="general", start_date=date(2026, 11, 19),
        due_date=date(2026, 11, 20), recurrence="none", recurrence_years=1,
        schedule_manually_edited=False, status="open", completed_at=None,
        created_at=None, updated_at=None,
    )
    session = FakeSession(task)
    # policy_id is simply absent from the payload (e.g. an n8n call that edits only the title).
    data = TaskUpdate(
        title="Задача", start_date=date(2026, 11, 19), due_date=date(2026, 11, 20), status="open",
    )
    updated = update_task(session, task.id, data)
    assert task.policy_id == policy_id
    assert updated["policy_id"] == policy_id


def _schedule_task(flag, start, due):
    return SimpleNamespace(
        id=uuid4(), client_id=None, request_id=None, policy_id=None, client=None, request=None,
        title="Задача", description=None, task_type="general", start_date=start, due_date=due,
        recurrence="none", recurrence_years=1, schedule_manually_edited=flag, status="open",
        completed_at=None, created_at=None, updated_at=None,
    )


def test_update_task_can_return_to_auto_schedule(monkeypatch):
    from auto_insurer.services import tasks as tasks_service

    monkeypatch.setattr(tasks_service, "shift_successors", lambda *a, **k: None)
    task = _schedule_task(True, date(2026, 11, 19), date(2026, 11, 20))
    session = FakeSession(task)
    data = TaskUpdate(
        title="Задача", start_date=date(2026, 11, 19), due_date=date(2026, 11, 20),
        status="open", schedule_manually_edited=False,
    )
    tasks_service.update_task(session, task.id, data)
    assert task.schedule_manually_edited is False


def test_update_task_with_new_dates_marks_the_schedule_manual(monkeypatch):
    from auto_insurer.services import tasks as tasks_service

    monkeypatch.setattr(tasks_service, "shift_successors", lambda *a, **k: None)
    task = _schedule_task(False, date(2026, 11, 19), date(2026, 11, 20))
    session = FakeSession(task)
    data = TaskUpdate(
        title="Задача", start_date=date(2026, 11, 21), due_date=date(2026, 11, 22),
        status="open", schedule_manually_edited=False,
    )
    tasks_service.update_task(session, task.id, data)
    assert task.schedule_manually_edited is True


def test_policy_drawer_task_links_the_policy():
    script = (STATIC / "policy-drawer.js").read_text(encoding="utf-8")
    assert "policy_id: policy.id" in script


def test_duplicate_policy_is_flushed_before_the_renewal_task():
    source = (ROOT / "src/auto_insurer/services/issued_policies.py").read_text(encoding="utf-8")
    flush_at = source.index("session.flush()", source.index("session.add(policy)"))
    task_at = source.index("safe_ensure_renewal_task(session, request, policy)")
    assert flush_at < task_at
    assert "session.rollback()" in source
    assert "Полис этой страховой компании с таким номером уже записан." in source


def test_policy_link_migration_chain():
    migration = (ROOT / "alembic/versions/0040_task_policy_link.py").read_text(encoding="utf-8")
    assert 'revision = "0040_task_policy_link"' in migration
    assert 'down_revision = "0039_activity_events"' in migration
    assert 'add_column' in migration and 'drop_column' in migration
    assert 'fk_tasks_policy_id' in migration
