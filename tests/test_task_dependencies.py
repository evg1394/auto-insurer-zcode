"""Finish-to-start task dependencies: the model, the cycle guard and the successor shifts."""
import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from auto_insurer.models import TaskDependency
from auto_insurer.services.task_dependencies import (
    _would_cycle,
    dependency_links,
    set_dependencies,
    shift_successors,
)

ROOT = Path(__file__).resolve().parents[1]


class _Result:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows


def _task(title, start, due, status="open"):
    return SimpleNamespace(
        id=uuid4(), title=title, status=status, start_date=start, due_date=due,
        schedule_manually_edited=False,
    )


class _GraphSession:
    """Fake for `_would_cycle`: maps a task to its direct predecessors."""

    def __init__(self, edges):
        self.edges = edges

    def scalars(self, statement):
        params = statement.compile().params
        current = next(iter(params.values()))
        return _Result(self.edges.get(current, []))


class _ShiftSession:
    """Fake for `shift_successors`: maps a task to its direct successors."""

    def __init__(self, tasks, successors):
        self.tasks = {task.id: task for task in tasks}
        self.successors = successors

    def get(self, model, key):
        return self.tasks.get(key)

    def scalars(self, statement):
        params = statement.compile().params
        current = next(iter(params.values()))
        return _Result(
            self.tasks[value] for value in self.successors.get(current, []) if value in self.tasks
        )


def test_task_dependency_model_has_pair_and_self_constraints():
    table = TaskDependency.__table__
    assert table.name == "task_dependencies"
    names = {constraint.name for constraint in table.constraints}
    assert "uq_task_dependencies_pair" in names
    assert "ck_task_dependencies_not_self" in names
    assert {"id", "task_id", "depends_on_id", "created_at"} <= set(table.columns.keys())


def test_task_dependencies_migration_is_chained_and_reversible():
    migration = (ROOT / "alembic/versions/0044_task_dependencies.py").read_text(encoding="utf-8")
    assert 'revision = "0044_task_dependencies"' in migration
    assert 'down_revision = "0043_idempotency_keys"' in migration
    assert 'ondelete="CASCADE"' in migration
    assert "def downgrade" in migration and "drop_table" in migration


def test_task_dependencies_migration_renders_offline_sql():
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0043_idempotency_keys:head", "--sql"],
        capture_output=True, text=True, timeout=120, check=False,
        encoding="utf-8", errors="replace",
        env={"AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db", "PATH": os.environ.get("PATH", ""),
             "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert "CREATE TABLE task_dependencies" in result.stdout
    assert "uq_task_dependencies_pair" in result.stdout
    assert "ck_task_dependencies_not_self" in result.stdout


def test_cycle_detection_follows_the_predecessor_chain():
    first, second, other = uuid4(), uuid4(), uuid4()
    session = _GraphSession({second: [first], first: []})
    assert _would_cycle(session, first, second) is True
    assert _would_cycle(session, first, other) is False


def test_set_dependencies_rejects_a_task_that_depends_on_itself():
    task = _task("Задача", date(2026, 1, 1), date(2026, 1, 2))

    class _Getter:
        def get(self, model, key):
            return task

    with pytest.raises(ValueError, match="от себя"):
        set_dependencies(_Getter(), task.id, [task.id])


def test_shift_successors_pushes_the_chain_and_keeps_durations():
    first = _task("A", date(2026, 1, 1), date(2026, 1, 5))
    second = _task("B", date(2026, 1, 3), date(2026, 1, 8))
    third = _task("C", date(2026, 1, 6), date(2026, 1, 9))
    session = _ShiftSession([first, second, third], {first.id: [second.id], second.id: [third.id]})
    changed = shift_successors(session, first.id)
    assert second.start_date == date(2026, 1, 5)
    assert second.due_date == date(2026, 1, 10)
    assert third.start_date == date(2026, 1, 10)
    assert third.due_date == date(2026, 1, 13)
    assert {task.id for task in changed} == {second.id, third.id}
    assert second.schedule_manually_edited is True


def test_shift_successors_skips_closed_tasks():
    first = _task("A", date(2026, 1, 1), date(2026, 1, 5))
    closed = _task("B", date(2026, 1, 3), date(2026, 1, 8), status="completed")
    session = _ShiftSession([first, closed], {first.id: [closed.id]})
    assert shift_successors(session, first.id) == []
    assert closed.start_date == date(2026, 1, 3)


def test_dependency_links_returns_predecessor_successor_pairs():
    class _Links:
        def scalars(self, statement):
            return _Result([
                SimpleNamespace(depends_on_id=uuid4(), task_id=uuid4()),
            ])

    links = dependency_links(_Links(), [uuid4(), uuid4()])
    assert len(links) == 1 and links[0][0] != links[0][1]
    assert dependency_links(_Links(), []) == []
