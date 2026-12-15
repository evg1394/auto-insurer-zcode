"""Trash for deleted tasks and policies: payloads, restore, purge and the delete hooks."""
import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.models import Client, DeletedItem, IssuedPolicy, Task
from auto_insurer.services.tasks import delete_task
from auto_insurer.services.trash import (
    list_deleted,
    policy_payload,
    purge_item,
    restore_item,
    task_payload,
)

ROOT = Path(__file__).resolve().parents[1]


def _task():
    return SimpleNamespace(
        id=uuid4(), client_id=uuid4(), request_id=uuid4(), policy_id=None,
        title="Позвонить клиенту", description="уточнить данные", status="open",
        task_type="general", start_date=date(2026, 1, 1), due_date=date(2026, 1, 5),
        base_start_date=date(2026, 1, 1), base_due_date=date(2026, 1, 5),
        recurrence="none", recurrence_years=1, schedule_manually_edited=False,
        completed_at=None,
    )


def _policy():
    return SimpleNamespace(
        id=uuid4(), client_id=uuid4(), request_id=None, vehicle_id=None, quote_id=None,
        insurer_name="Тестовая СК", product_name="ОСАГО", policy_number="1234567890",
        status="issued", payment_status="paid", source="crm",
        premium_amount=Decimal("5000.00"), commission_amount=Decimal("500.00"),
        currency="RUB", issued_at=date(2026, 1, 10), start_date=date(2026, 1, 11),
        end_date=date(2027, 1, 10), notes="тест",
    )


class _Session:
    def __init__(self, items=(), existing=None):
        self.items = {item.id: item for item in items}
        self.existing = existing or {}
        self.added = []
        self.deleted = []
        self.committed = 0

    def get(self, model, key):
        if model is DeletedItem:
            return self.items.get(key)
        return self.existing.get((model, key))

    def add(self, obj):
        self.added.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.committed += 1

    def scalar(self, statement):
        return None


def test_task_and_policy_payloads_are_json_safe():
    task = task_payload(_task())
    assert task["start_date"] == "2026-01-01" and task["completed_at"] is None
    policy = policy_payload(_policy())
    assert policy["premium_amount"] == "5000.00" and policy["issued_at"] == "2026-01-10"


def test_restore_task_recreates_it_and_removes_the_trash_row():
    task = _task()
    item = DeletedItem(
        id=uuid4(), entity_type="task", entity_id=task.id, title=task.title,
        payload=task_payload(task),
    )
    client_id = uuid4()
    session = _Session([item], {(Client, client_id): SimpleNamespace(id=client_id)})
    item.payload["client_id"] = str(client_id)
    assert restore_item(session, item.id) == "task"
    restored = session.added[0]
    assert restored.id == task.id and restored.title == task.title
    assert restored.start_date == date(2026, 1, 1)
    assert restored.client_id == client_id
    assert item in session.deleted and session.committed == 1


def test_restore_policy_recreates_it_with_decimal_amounts():
    policy = _policy()
    item = DeletedItem(
        id=uuid4(), entity_type="policy", entity_id=policy.id, title="Тестовая СК · ОСАГО",
        payload=policy_payload(policy),
    )
    session = _Session([item], {(Client, policy.client_id): SimpleNamespace(id=policy.client_id)})
    assert restore_item(session, item.id) == "policy"
    restored = session.added[0]
    assert isinstance(restored, IssuedPolicy)
    assert restored.premium_amount == Decimal("5000.00")
    assert restored.policy_number == "1234567890"
    assert restored.issued_at == date(2026, 1, 10)


def test_restore_rejects_a_missing_client_or_an_unknown_type():
    item = DeletedItem(
        id=uuid4(), entity_type="policy", entity_id=uuid4(), title="x",
        payload=policy_payload(_policy()),
    )
    try:
        restore_item(_Session([item]), item.id)
    except ValueError as error:
        assert "Клиент" in str(error)
    else:
        raise AssertionError("a policy without its client must not be restored")


def test_purge_removes_only_the_trash_row():
    item = DeletedItem(id=uuid4(), entity_type="task", entity_id=uuid4(), title="x", payload={})
    session = _Session([item])
    assert purge_item(session, item.id) is True
    assert item in session.deleted and session.committed == 1
    assert purge_item(_Session(), uuid4()) is False


def test_list_deleted_reads_the_trash():
    item = DeletedItem(id=uuid4(), entity_type="task", entity_id=uuid4(), title="x", payload={})

    class _List:
        def scalars(self, statement):
            return SimpleNamespace(all=lambda: [item])

    assert list_deleted(_List()) == [item]


class _DeleteSession:
    def __init__(self, task):
        self.task = task
        self.added = []
        self.deleted = []
        self.committed = 0

    def get(self, model, key):
        return self.task if model is Task else None

    def add(self, obj):
        self.added.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.committed += 1


def test_delete_task_puts_it_in_the_trash():
    task = _task()
    session = _DeleteSession(task)
    assert delete_task(session, task.id) is True
    assert isinstance(session.added[0], DeletedItem)
    assert session.added[0].entity_type == "task"
    assert session.deleted == [task]


def test_deleted_items_migration_is_chained_and_reversible():
    migration = (ROOT / "alembic/versions/0045_deleted_items.py").read_text(encoding="utf-8")
    assert 'revision = "0045_deleted_items"' in migration
    assert 'down_revision = "0044_task_dependencies"' in migration
    assert "def downgrade" in migration and "drop_table" in migration


def test_deleted_items_migration_renders_offline_sql():
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0044_task_dependencies:head", "--sql"],
        capture_output=True, text=True, timeout=120, check=False,
        encoding="utf-8", errors="replace",
        env={"AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db", "PATH": os.environ.get("PATH", ""),
             "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert "CREATE TABLE deleted_items" in result.stdout
