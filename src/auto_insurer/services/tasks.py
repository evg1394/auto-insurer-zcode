from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, Task
from ..schemas import TaskCreate, TaskUpdate


def add_years(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        # 29 February -> 28 February in a non-leap year.
        return value.replace(year=value.year + years, day=28)


def _client_name(client: Client | None) -> str | None:
    if client is None:
        return None
    return " ".join(part for part in (client.last_name, client.first_name, client.middle_name) if part) or None


def _task_read(task: Task) -> dict:
    return {
        "id": task.id,
        "client_id": task.client_id,
        "client_name": _client_name(task.client),
        "title": task.title,
        "description": task.description,
        "status": task.status,
        "task_type": task.task_type,
        "start_date": task.start_date,
        "due_date": task.due_date,
        "recurrence": task.recurrence,
        "recurrence_years": task.recurrence_years,
        "schedule_manually_edited": task.schedule_manually_edited,
        "completed_at": task.completed_at,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
    }


def list_tasks(session: Session, *, status: str | None = None, limit: int = 100) -> list[dict]:
    query = select(Task).order_by(Task.due_date.asc(), Task.start_date.asc()).limit(limit)
    if status:
        query = query.where(Task.status == status)
    tasks = session.scalars(query).all()
    return [_task_read(task) for task in tasks]


def get_task(session: Session, task_id: UUID) -> dict | None:
    task = session.get(Task, task_id)
    return _task_read(task) if task else None


def create_task(session: Session, data: TaskCreate) -> dict:
    task = Task(
        id=uuid4(),
        client_id=data.client_id,
        title=data.title.strip(),
        description=data.description,
        task_type=data.task_type,
        start_date=data.start_date,
        due_date=data.due_date,
        recurrence=data.recurrence,
        recurrence_years=data.recurrence_years,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return _task_read(task)


def update_task(session: Session, task_id: UUID, data: TaskUpdate) -> dict | None:
    task = session.get(Task, task_id)
    if task is None:
        return None

    schedule_changed = task.start_date != data.start_date or task.due_date != data.due_date
    task.client_id = data.client_id
    task.title = data.title.strip()
    task.description = data.description
    task.task_type = data.task_type
    task.start_date = data.start_date
    task.due_date = data.due_date
    task.recurrence = data.recurrence
    task.recurrence_years = data.recurrence_years
    task.status = data.status
    task.schedule_manually_edited = data.schedule_manually_edited or schedule_changed
    if task.status == "completed" and task.completed_at is None:
        task.completed_at = datetime.now(timezone.utc)
    elif task.status != "completed":
        task.completed_at = None
    session.commit()
    session.refresh(task)
    return _task_read(task)


def complete_task(
    session: Session, task_id: UUID, *, create_next: bool = False
) -> tuple[dict | None, dict | None, bool, str | None]:
    task = session.get(Task, task_id)
    if task is None:
        return None, None, False, None

    task.status = "completed"
    task.completed_at = datetime.now(timezone.utc)

    if task.recurrence != "annually":
        session.commit()
        session.refresh(task)
        return _task_read(task), None, False, None

    if task.schedule_manually_edited and not create_next:
        session.commit()
        session.refresh(task)
        return (
            _task_read(task),
            None,
            True,
            "Сроки этой задачи были изменены вручную. Выберите способ создания следующей задачи.",
        )

    next_start = add_years(task.start_date, task.recurrence_years)
    next_due = add_years(task.due_date, task.recurrence_years)
    next_task = Task(
        id=uuid4(),
        client_id=task.client_id,
        title=task.title,
        description=task.description,
        task_type=task.task_type,
        start_date=next_start,
        due_date=next_due,
        recurrence=task.recurrence,
        recurrence_years=task.recurrence_years,
        schedule_manually_edited=False,
    )
    session.add(next_task)
    session.commit()
    session.refresh(task)
    session.refresh(next_task)
    return _task_read(task), _task_read(next_task), False, None


def create_next_task_from_current(
    session: Session, task_id: UUID, mode: str
) -> dict | None:
    task = session.get(Task, task_id)
    if task is None:
        return None
    if task.recurrence != "annually":
        raise ValueError("Для этой задачи ежегодное повторение не включено.")

    if mode == "original":
        start_date = add_years(task.start_date, task.recurrence_years)
        due_date = add_years(task.due_date, task.recurrence_years)
    elif mode == "current":
        start_date = add_years(task.start_date, task.recurrence_years)
        due_date = add_years(task.due_date, task.recurrence_years)
    else:
        raise ValueError("Неизвестный режим создания следующей задачи.")

    next_task = Task(
        id=uuid4(),
        client_id=task.client_id,
        title=task.title,
        description=task.description,
        task_type=task.task_type,
        start_date=start_date,
        due_date=due_date,
        recurrence=task.recurrence,
        recurrence_years=task.recurrence_years,
        schedule_manually_edited=False,
    )
    session.add(next_task)
    session.commit()
    session.refresh(next_task)
    return _task_read(next_task)
