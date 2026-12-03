from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest, Task
from ..schemas import TaskCreate, TaskUpdate
from .activity import record_event
from .task_dependencies import shift_successors
from .trash import store_deleted, task_payload


def add_years(value: date, years: int) -> date:
    try:
        return value.replace(year=value.year + years)
    except ValueError:
        return value.replace(year=value.year + years, day=28)


def _client_name(client: Client | None) -> str | None:
    if client is None:
        return None
    if getattr(client, "client_type", "person") == "organization":
        return getattr(client, "organization_name", None) or None
    return " ".join(part for part in (client.last_name, client.first_name, client.middle_name) if part) or None


def _task_read(task: Task) -> dict:
    return {
        "id": task.id,
        "client_id": task.client_id,
        "client_name": _client_name(task.client),
        "request_id": task.request_id,
        "request_title": task.request.title if task.request else None,
        "policy_id": getattr(task, "policy_id", None),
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


ACTIVE_TASK_STATUSES = ("open", "in_progress")


def list_tasks(
    session: Session,
    *,
    status: str | None = None,
    statuses: list[str] | None = None,
    client_id: UUID | None = None,
    request_id: UUID | None = None,
    limit: int = 100,
    task_type: str | None = None,
    due_from: date | None = None,
    due_to: date | None = None,
    query: str = "",
) -> list[dict]:
    statement = select(Task)
    if query:
        statement = statement.outerjoin(Client, Task.client_id == Client.id).outerjoin(
            InsuranceRequest, Task.request_id == InsuranceRequest.id
        )
        text = f"%{query}%"
        statement = statement.where(
            or_(
                Task.title.ilike(text),
                Client.last_name.ilike(text),
                Client.first_name.ilike(text),
                Client.middle_name.ilike(text),
                Client.organization_name.ilike(text),
                InsuranceRequest.title.ilike(text),
            )
        )
    if statuses:
        statement = statement.where(Task.status.in_(statuses))
    elif status:
        statement = statement.where(Task.status == status)
    if client_id:
        statement = statement.where(Task.client_id == client_id)
    if request_id:
        statement = statement.where(Task.request_id == request_id)
    if task_type:
        statement = statement.where(Task.task_type == task_type)
    if due_from is not None:
        statement = statement.where(Task.due_date >= due_from)
    if due_to is not None:
        statement = statement.where(Task.due_date <= due_to)
    statement = statement.order_by(Task.due_date.asc(), Task.start_date.asc()).limit(limit)
    return [_task_read(task) for task in session.scalars(statement).all()]


def task_counts(session: Session, *, today: date | None = None) -> dict[str, int]:
    """Numbers for the «Задачи» page: overdue/today/week/open/completed over the whole notebook."""
    reference = today or date.today()
    week_end = reference + timedelta(days=7)

    def count(*conditions) -> int:
        return session.scalar(
            select(func.count()).select_from(Task).where(*conditions)
        ) or 0

    return {
        "total": count(),
        "active": count(Task.status.in_(ACTIVE_TASK_STATUSES)),
        "new": count(Task.status == "open"),
        "in_progress": count(Task.status == "in_progress"),
        "completed": count(Task.status == "completed"),
        "overdue": count(Task.status.in_(ACTIVE_TASK_STATUSES), Task.due_date < reference),
        "today": count(Task.status.in_(ACTIVE_TASK_STATUSES), Task.due_date == reference),
        "week": count(
            Task.status.in_(ACTIVE_TASK_STATUSES),
            Task.due_date > reference,
            Task.due_date <= week_end,
        ),
    }


def start_task(session: Session, task_id: UUID) -> dict | None:
    """«Взять в работу»: the task stays visible, but no longer waits for a decision."""
    task = session.get(Task, task_id)
    if task is None:
        return None
    if task.status not in ACTIVE_TASK_STATUSES:
        raise ValueError("Эту задачу уже нельзя взять в работу: она закрыта.")
    if task.status == "open":
        task.status = "in_progress"
        task.completed_at = None
    # Legacy automatic tasks were named as an instruction; once accepted it must not ask to be accepted.
    if task.title.startswith("Взять в работу:"):
        task.title = task.title.replace("Взять в работу:", "Заявка:", 1)
    if task.task_type == "request" and task.request_id is not None:
        from ..models import InsuranceRequest
        from .status_history import change_request_status

        request = session.get(InsuranceRequest, task.request_id)
        if request is not None and request.status == "draft":
            change_request_status(session, request, "calculating", "task")
    session.commit()
    session.refresh(task)
    return _task_read(task)


def get_task(session: Session, task_id: UUID) -> dict | None:
    task = session.get(Task, task_id)
    return _task_read(task) if task else None


def _resolve_request(session: Session, client_id: UUID | None, request_id: UUID | None) -> tuple[UUID | None, InsuranceRequest | None]:
    if request_id is None:
        return client_id, None
    request = session.get(InsuranceRequest, request_id)
    if request is None:
        raise ValueError("Заявка не найдена.")
    if client_id is not None and client_id != request.client_id:
        raise ValueError("Заявка не относится к выбранному клиенту.")
    return request.client_id, request


def create_task(session: Session, data: TaskCreate) -> dict:
    client_id, request = _resolve_request(session, data.client_id, data.request_id)
    task = Task(
        id=uuid4(),
        client_id=client_id,
        request_id=request.id if request else None,
        policy_id=data.policy_id,
        title=data.title.strip(),
        description=data.description,
        task_type=data.task_type,
        start_date=data.start_date,
        due_date=data.due_date,
        base_start_date=data.start_date,
        base_due_date=data.due_date,
        recurrence=data.recurrence,
        recurrence_years=data.recurrence_years,
    )
    session.add(task)
    session.commit()
    session.refresh(task)
    return _task_read(task)


def dismiss_task(session: Session, task_id: UUID) -> dict | None:
    """«Снять напоминание»: keep the record but stop showing it as open."""
    task = session.get(Task, task_id)
    if task is None:
        return None
    task.status = "cancelled"
    task.completed_at = datetime.now(UTC)
    session.commit()
    session.refresh(task)
    return _task_read(task)


def delete_task(session: Session, task_id: UUID) -> bool:
    task = session.get(Task, task_id)
    if task is None:
        return False
    store_deleted(session, "task", task.id, task.title, task_payload(task))
    session.delete(task)
    session.commit()
    return True


def update_task(session: Session, task_id: UUID, data: TaskUpdate) -> dict | None:
    task = session.get(Task, task_id)
    if task is None:
        return None
    schedule_changed = task.start_date != data.start_date or task.due_date != data.due_date
    client_id, request = _resolve_request(session, data.client_id, data.request_id)
    task.client_id = client_id
    task.request_id = request.id if request else None
    task.policy_id = data.policy_id
    task.title = data.title.strip()
    task.description = data.description
    task.task_type = data.task_type
    task.start_date = data.start_date
    task.due_date = data.due_date
    task.recurrence = data.recurrence
    task.recurrence_years = data.recurrence_years
    task.status = data.status
    task.schedule_manually_edited = data.schedule_manually_edited or schedule_changed or task.schedule_manually_edited
    if task.status == "completed" and task.completed_at is None:
        task.completed_at = datetime.now(UTC)
    elif task.status != "completed":
        task.completed_at = None
    if schedule_changed:
        shift_successors(session, task_id)
    session.commit()
    session.refresh(task)
    return _task_read(task)


def reschedule_task(session: Session, task_id: UUID, start_date: date, due_date: date) -> dict | None:
    """Move or stretch a task on the Gantt: only the dates change, and the schedule becomes manual."""
    task = session.get(Task, task_id)
    if task is None:
        return None
    if due_date < start_date:
        raise ValueError("Срок окончания задачи не может быть раньше начала.")
    task.start_date = start_date
    task.due_date = due_date
    task.schedule_manually_edited = True
    shift_successors(session, task_id)
    session.commit()
    session.refresh(task)
    return _task_read(task)


def _next_dates(task: Task, mode: str) -> tuple[date, date]:
    if mode == "original":
        return add_years(task.base_start_date, task.recurrence_years), add_years(task.base_due_date, task.recurrence_years)
    if mode == "current":
        return add_years(task.start_date, task.recurrence_years), add_years(task.due_date, task.recurrence_years)
    raise ValueError("Неизвестный режим создания следующей задачи.")


def create_next_task_from_current(session: Session, task: Task, mode: str) -> dict:
    if task.recurrence != "annually":
        raise ValueError("Для этой задачи ежегодное повторение не включено.")
    start_date, due_date = _next_dates(task, mode)
    # Idempotent: a double click or a retry must not create the same follow-up task twice.
    existing = session.scalar(
        select(Task)
        .where(
            Task.client_id == task.client_id,
            Task.request_id == task.request_id,
            Task.title == task.title,
            Task.start_date == start_date,
            Task.due_date == due_date,
            Task.status == "open",
        )
        .limit(1)
    )
    if existing is not None:
        return _task_read(existing)
    next_task = Task(
        id=uuid4(),
        client_id=task.client_id,
        request_id=task.request_id,
        policy_id=task.policy_id,
        title=task.title,
        description=task.description,
        task_type=task.task_type,
        start_date=start_date,
        due_date=due_date,
        base_start_date=start_date,
        base_due_date=due_date,
        recurrence=task.recurrence,
        recurrence_years=task.recurrence_years,
        schedule_manually_edited=False,
    )
    session.add(next_task)
    session.commit()
    session.refresh(next_task)
    return _task_read(next_task)


def complete_task(session: Session, task_id: UUID, *, create_next: bool = False, next_mode: str = "original") -> tuple[dict | None, dict | None, bool, str | None]:
    task = session.get(Task, task_id)
    if task is None:
        return None, None, False, None
    task.status = "completed"
    task.completed_at = datetime.now(UTC)
    record_event(
        session, "task.completed",
        entity_type="task", entity_id=task.id,
        client_id=task.client_id, request_id=task.request_id,
        title=task.title,
    )
    if task.recurrence != "annually":
        session.commit()
        session.refresh(task)
        return _task_read(task), None, False, None
    if task.schedule_manually_edited and not create_next:
        session.commit()
        session.refresh(task)
        return _task_read(task), None, True, "Сроки задачи были изменены вручную. Выберите, как создать следующую задачу."
    next_task = create_next_task_from_current(session, task, next_mode)
    session.refresh(task)
    return _task_read(task), next_task, False, None
