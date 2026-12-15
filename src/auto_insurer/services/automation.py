"""Event-driven tasks (stage 7). Every function is idempotent and must never block the caller."""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models import InsuranceRequest, IssuedPolicy, Task
from .integrations import resolve_credentials
from .request_statuses import STATUS_LABELS

logger = logging.getLogger(__name__)
# The renewal tracker starts at 60 days, so the automatic task should too.
RENEWAL_LEAD_DAYS = 60
RENEWAL_WINDOW_DAYS = 14
REQUEST_TASK_TYPE = "request"
TERMINAL_REQUEST_STATUSES = {"issued", "refused", "cancelled", "won"}
# One «next action» task per request, chosen by the stage. (title, days until due)
REQUEST_STAGE_ACTIONS = {
    "draft": ("Собрать данные по заявке", 1),
    "awaiting_documents": ("Собрать документы", 2),
    "calculating": ("Сделать расчёт", 1),
    "quote_sent": ("Узнать решение клиента", 2),
    "underwriting": ("Получить решение СК", 2),
    "awaiting_payment": ("Проконтролировать оплату", 2),
}


def renewal_task_dates(end_date: date, today: date) -> tuple[date, date] | None:
    """(start, due) for a renewal task, or None when the policy has already ended."""
    if end_date < today:
        return None
    due = max(end_date - timedelta(days=RENEWAL_LEAD_DAYS), today)
    start = max(due - timedelta(days=RENEWAL_WINDOW_DAYS), today)
    return start, due


def _renewal_title(policy: IssuedPolicy) -> str:
    # Number-free on purpose: the number is often entered only after payment.
    return f"Продление полиса {policy.insurer_name} до {policy.end_date.strftime('%d.%m.%Y')}"


def _client_renewal_description(policy: IssuedPolicy) -> str:
    lead = f"Полис действует до {policy.end_date.strftime('%d.%m.%Y')}. "
    if getattr(policy, "source", "crm") == "external":
        return lead + "Оформлен не у нас: предложить продление заранее."
    return lead + "Продлить полис клиента."


def ensure_renewal_task(
    session: Session, request: InsuranceRequest, policy: IssuedPolicy, today: date | None = None
) -> Task | None:
    """Create one open renewal task for an active policy; returns it, or None if not needed."""
    if policy.status not in {"issued", "active"}:
        return None
    dates = renewal_task_dates(policy.end_date, today or date.today())
    if dates is None:
        return None
    title = _renewal_title(policy)
    existing = session.scalar(
        select(Task.id).where(
            Task.request_id == request.id,
            Task.task_type == "renewal",
            Task.status.in_(("open", "in_progress")),
            or_(Task.policy_id == policy.id, and_(Task.policy_id.is_(None), Task.title == title)),
        )
    )
    if existing is not None:
        return None
    start, due = dates
    task = Task(
        id=uuid4(), client_id=request.client_id, request_id=request.id, policy_id=policy.id,
        title=title,
        description=f"Полис действует до {policy.end_date.strftime('%d.%m.%Y')}. "
        "Создано автоматически при оформлении полиса.",
        task_type="renewal", start_date=start, due_date=due, base_start_date=start,
        base_due_date=due, recurrence="none", recurrence_years=1,
    )
    session.add(task)
    return task


def safe_ensure_renewal_task(
    session: Session, request: InsuranceRequest, policy: IssuedPolicy, today: date | None = None
) -> None:
    """Never raises: a failed automation must not lose the policy the user just saved."""
    if not resolve_credentials(session, "auto_renewal_task").available:
        return
    try:
        with session.begin_nested():
            ensure_renewal_task(session, request, policy, today)
    except SQLAlchemyError as error:
        logger.warning("Renewal task was not created: %s", type(error).__name__)


def ensure_client_renewal_task(
    session: Session, policy: IssuedPolicy, today: date | None = None
) -> Task | None:
    """Renewal task for a policy that has no CRM request (brought from another agent)."""
    if policy.status not in {"issued", "active"} or policy.request_id is not None:
        return None
    dates = renewal_task_dates(policy.end_date, today or date.today())
    if dates is None:
        return None
    existing = session.scalar(
        select(Task.id).where(
            Task.policy_id == policy.id,
            Task.task_type == "renewal",
            Task.status.in_(("open", "in_progress")),
        )
    )
    if existing is not None:
        return None
    start, due = dates
    task = Task(
        id=uuid4(), client_id=policy.client_id, request_id=None, policy_id=policy.id,
        title=_renewal_title(policy),
        description=_client_renewal_description(policy),
        task_type="renewal", start_date=start, due_date=due, base_start_date=start,
        base_due_date=due, recurrence="none", recurrence_years=1,
    )
    session.add(task)
    return task


def safe_ensure_client_renewal_task(
    session: Session, policy: IssuedPolicy, today: date | None = None
) -> None:
    """Never raises: a failed reminder must not lose the policy the agent just added."""
    if not resolve_credentials(session, "auto_renewal_task").available:
        return
    try:
        with session.begin_nested():
            ensure_client_renewal_task(session, policy, today)
    except SQLAlchemyError as error:
        logger.warning("Client renewal task was not created: %s", type(error).__name__)


def sync_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> Task | None:
    """Keep exactly one open «next action» task for a request, matching its current stage.

    A finished request closes its task. A stage change updates the same task instead of creating a second
    one, so the request never duplicates itself in the task feed. The agent may edit the due date; a manual
    schedule is preserved.
    """
    if request.status in TERMINAL_REQUEST_STATUSES:
        complete_request_tasks(session, request.id)
        return None
    action = REQUEST_STAGE_ACTIONS.get(request.status)
    if action is None:
        return None
    title, days = action
    today = today or date.today()
    due = today + timedelta(days=days)
    existing = session.scalar(
        select(Task).where(
            Task.request_id == request.id,
            Task.task_type == REQUEST_TASK_TYPE,
            Task.status.in_(("open", "in_progress")),
        )
    )
    description = (
        f"Следующее действие по заявке на этапе «{STATUS_LABELS.get(request.status, request.status)}»."
        " Создано автоматически."
    )
    if existing is not None:
        existing.title = title
        existing.description = description
        if not existing.schedule_manually_edited:
            existing.start_date = today
            existing.due_date = due
            existing.base_start_date = today
            existing.base_due_date = due
        return existing
    task = Task(
        id=uuid4(), client_id=request.client_id, request_id=request.id,
        title=title, description=description,
        task_type=REQUEST_TASK_TYPE, start_date=today, due_date=due,
        base_start_date=today, base_due_date=due, recurrence="none", recurrence_years=1,
        status="open",
    )
    session.add(task)
    return task


def ensure_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> Task | None:
    """Backward-compatible name for the one-task-per-request rule."""
    return sync_request_task(session, request, today)


def safe_sync_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> None:
    """Never blocks the request: a failed task must not lose the request the agent just saved."""
    try:
        with session.begin_nested():
            sync_request_task(session, request, today)
    except SQLAlchemyError as error:
        logger.warning("Request task was not synced: %s", type(error).__name__)


def safe_ensure_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> None:
    safe_sync_request_task(session, request, today)


def next_request_task(session: Session, request_id) -> Task | None:
    """The single open «next action» task of a request, if it exists."""
    return session.scalar(
        select(Task)
        .where(
            Task.request_id == request_id,
            Task.task_type == REQUEST_TASK_TYPE,
            Task.status.in_(("open", "in_progress")),
        )
        .order_by(Task.created_at.desc())
    )


def complete_request_tasks(session: Session, request_id) -> int:
    """Close the open automatic task(s) of a finished request. The caller commits."""
    result = session.execute(
        update(Task)
        .where(
            Task.request_id == request_id,
            Task.task_type == REQUEST_TASK_TYPE,
            Task.status.in_(("open", "in_progress")),
        )
        .values(status="completed", completed_at=datetime.now(UTC))
    )
    return result.rowcount or 0


def backfill_renewal_tasks(session: Session, today: date | None = None) -> int:
    """Create renewal tasks for already recorded, still valid policies that never got one.

    A policy is skipped when the same request already has a renewal task with the same title in ANY
    status, so tasks the agent completed or deleted-by-completing are not recreated. Returns the count.
    """
    today = today or date.today()
    created = 0
    rows = session.execute(
        select(IssuedPolicy, InsuranceRequest)
        .join(InsuranceRequest, InsuranceRequest.id == IssuedPolicy.request_id)
        .where(IssuedPolicy.status.in_(("issued", "active")), IssuedPolicy.end_date >= today)
    ).all()
    for policy, request in rows:
        done_before = session.scalar(
            select(Task.id).where(
                Task.request_id == request.id,
                Task.task_type == "renewal",
                or_(
                    Task.policy_id == policy.id,
                    and_(Task.policy_id.is_(None), Task.title == _renewal_title(policy)),
                ),
            ).limit(1)
        )
        if done_before is not None:
            continue
        if ensure_renewal_task(session, request, policy, today) is not None:
            created += 1
    external = session.scalars(
        select(IssuedPolicy).where(
            IssuedPolicy.status.in_(("issued", "active")),
            IssuedPolicy.end_date >= today,
            IssuedPolicy.request_id.is_(None),
        )
    ).all()
    for policy in external:
        done_before = session.scalar(
            select(Task.id).where(Task.policy_id == policy.id).limit(1)
        )
        if done_before is not None:
            continue
        if ensure_client_renewal_task(session, policy, today) is not None:
            created += 1
    return created
