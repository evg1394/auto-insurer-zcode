"""Finish-to-start task links for the Gantt.

`task_id` depends on `depends_on_id`: the successor may start on the day the predecessor is due, never
earlier. Creating a link or moving a predecessor pushes the active successors and their successors forward,
keeping each task's duration.
"""
from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Task, TaskDependency
from ..schemas import TaskDependenciesRead, TaskDependencyRead

ACTIVE_STATUSES = ("open", "in_progress")


def _read(task: Task) -> TaskDependencyRead:
    return TaskDependencyRead(
        id=task.id,
        title=task.title,
        status=task.status,
        start_date=task.start_date,
        due_date=task.due_date,
    )


def list_dependencies(session: Session, task_id: UUID) -> TaskDependenciesRead | None:
    if session.get(Task, task_id) is None:
        return None
    depends_on = session.scalars(
        select(Task)
        .join(TaskDependency, TaskDependency.depends_on_id == Task.id)
        .where(TaskDependency.task_id == task_id)
        .order_by(Task.due_date, Task.title)
    ).all()
    dependents = session.scalars(
        select(Task)
        .join(TaskDependency, TaskDependency.task_id == Task.id)
        .where(TaskDependency.depends_on_id == task_id)
        .order_by(Task.start_date, Task.title)
    ).all()
    return TaskDependenciesRead(
        depends_on=[_read(task) for task in depends_on],
        dependents=[_read(task) for task in dependents],
    )


def _would_cycle(session: Session, task_id: UUID, depends_on_id: UUID) -> bool:
    """Whether `depends_on_id` already depends on `task_id` through the chain of predecessors."""
    stack = [depends_on_id]
    seen: set[UUID] = set()
    while stack:
        current = stack.pop()
        if current == task_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        stack.extend(
            session.scalars(
                select(TaskDependency.depends_on_id).where(TaskDependency.task_id == current)
            ).all()
        )
    return False


def _shift_successors(session: Session, task_id: UUID) -> list[Task]:
    changed: list[Task] = []
    queue = [task_id]
    seen: set[UUID] = set()
    while queue:
        current_id = queue.pop(0)
        if current_id in seen:
            continue
        seen.add(current_id)
        current = session.get(Task, current_id)
        if current is None:
            continue
        successors = session.scalars(
            select(Task)
            .join(TaskDependency, TaskDependency.task_id == Task.id)
            .where(TaskDependency.depends_on_id == current_id)
        ).all()
        for successor in successors:
            if successor.status not in ACTIVE_STATUSES:
                continue
            if successor.start_date >= current.due_date:
                continue
            delta = (current.due_date - successor.start_date).days
            successor.start_date = current.due_date
            successor.due_date = successor.due_date + timedelta(days=delta)
            successor.schedule_manually_edited = True
            changed.append(successor)
            queue.append(successor.id)
    return changed


def shift_successors(session: Session, task_id: UUID) -> list[Task]:
    """Push the active successors of a task; the caller commits."""
    return _shift_successors(session, task_id)


def set_dependencies(
    session: Session, task_id: UUID, depends_on_ids: list[UUID]
) -> TaskDependenciesRead | None:
    task = session.get(Task, task_id)
    if task is None:
        return None
    wanted: list[UUID] = []
    for value in depends_on_ids:
        if value == task_id:
            raise ValueError("Задача не может зависеть от себя.")
        if value not in wanted:
            wanted.append(value)
    predecessors = (
        session.scalars(select(Task).where(Task.id.in_(wanted))).all() if wanted else []
    )
    if len(predecessors) != len(wanted):
        raise ValueError("Задача-предшественник не найдена.")
    for predecessor in predecessors:
        if _would_cycle(session, task_id, predecessor.id):
            raise ValueError("Зависимости не могут образовывать цикл.")
    existing = {
        row.depends_on_id: row
        for row in session.scalars(
            select(TaskDependency).where(TaskDependency.task_id == task_id)
        ).all()
    }
    for value in wanted:
        if value not in existing:
            session.add(TaskDependency(task_id=task_id, depends_on_id=value))
    for value, row in existing.items():
        if value not in wanted:
            session.delete(row)
    session.flush()
    latest_due = max((item.due_date for item in predecessors), default=None)
    if (
        latest_due is not None
        and task.status in ACTIVE_STATUSES
        and task.start_date < latest_due
    ):
        delta = (latest_due - task.start_date).days
        task.start_date = latest_due
        task.due_date = task.due_date + timedelta(days=delta)
        task.schedule_manually_edited = True
        _shift_successors(session, task_id)
    session.commit()
    return list_dependencies(session, task_id)


def dependency_links(session: Session, task_ids: list[UUID]) -> list[tuple[UUID, UUID]]:
    """(predecessor, successor) pairs where both tasks are in the given set."""
    if not task_ids:
        return []
    rows = session.scalars(
        select(TaskDependency).where(
            TaskDependency.task_id.in_(task_ids),
            TaskDependency.depends_on_id.in_(task_ids),
        )
    ).all()
    return [(row.depends_on_id, row.task_id) for row in rows]
