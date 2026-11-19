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

logger = logging.getLogger(__name__)
# The renewal tracker starts at 60 days, so the automatic task should too.
RENEWAL_LEAD_DAYS = 60
RENEWAL_WINDOW_DAYS = 14
FOLLOW_UP_DAYS = 2
FOLLOW_UP_TITLE = "Узнать решение клиента"
REQUEST_TASK_TYPE = "request"
REQUEST_TASK_DESCRIPTION = (
    "Создано автоматически при появлении заявки. «Снять» — больше не напоминать по этой заявке."
)
TERMINAL_REQUEST_STATUSES = {"issued", "refused", "cancelled"}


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
            Task.status == "open",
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
            Task.status == "open",
        )
    )
    if existing is not None:
        return None
    start, due = dates
    task = Task(
        id=uuid4(), client_id=policy.client_id, request_id=None, policy_id=policy.id,
        title=_renewal_title(policy),
        description=f"Полис действует до {policy.end_date.strftime('%d.%m.%Y')}. "
        "Оформлен не у нас: предложить продление заранее.",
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


def ensure_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> Task | None:
    """One task per request: the agent's next action right after the request appears.

    It is created automatically and is the only task the request needs. The agent completes it when the
    work is done or dismisses it in one click; it is never recreated for the same request.
    """
    existing = session.scalar(
        select(Task.id).where(Task.request_id == request.id, Task.task_type == REQUEST_TASK_TYPE)
    )
    if existing is not None:
        return None
    start = today or date.today()
    due = start + timedelta(days=1)
    task = Task(
        id=uuid4(), client_id=request.client_id, request_id=request.id,
        title=f"Заявка: {request.title}"[:255],
        description=REQUEST_TASK_DESCRIPTION,
        task_type=REQUEST_TASK_TYPE, start_date=start, due_date=due,
        base_start_date=start, base_due_date=due, recurrence="none", recurrence_years=1,
        status="open",
    )
    session.add(task)
    return task


def safe_ensure_request_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> None:
    """Never blocks the request: a failed task must not lose the request the agent just created."""
    try:
        with session.begin_nested():
            ensure_request_task(session, request, today)
    except SQLAlchemyError as error:
        logger.warning("Request task was not created: %s", type(error).__name__)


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


def ensure_follow_up_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> Task | None:
    """One open «find out the client's decision» task per request, due in two days."""
    existing = session.scalar(
        select(Task.id).where(
            Task.request_id == request.id,
            Task.task_type == "follow_up",
            Task.status == "open",
        )
    )
    if existing is not None:
        return None
    start = today or date.today()
    due = start + timedelta(days=FOLLOW_UP_DAYS)
    task = Task(
        id=uuid4(), client_id=request.client_id, request_id=request.id, title=FOLLOW_UP_TITLE,
        description="Предложение передано клиенту. Создано автоматически.",
        task_type="follow_up", start_date=start, due_date=due, base_start_date=start,
        base_due_date=due, recurrence="none", recurrence_years=1,
    )
    session.add(task)
    return task


def safe_ensure_follow_up_task(
    session: Session, request: InsuranceRequest, today: date | None = None
) -> None:
    if not resolve_credentials(session, "auto_follow_up_task").available:
        return
    try:
        with session.begin_nested():
            ensure_follow_up_task(session, request, today)
    except SQLAlchemyError as error:
        logger.warning("Follow-up task was not created: %s", type(error).__name__)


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
