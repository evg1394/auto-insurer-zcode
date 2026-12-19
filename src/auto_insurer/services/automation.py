"""Event-driven tasks (stage 7). Every function is idempotent and must never block the caller."""
from __future__ import annotations

import logging
from datetime import date, timedelta
from uuid import uuid4

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models import InsuranceRequest, IssuedPolicy, Task
from .integrations import resolve_credentials

logger = logging.getLogger(__name__)
# The renewal tracker starts at 60 days, so the automatic task should too.
RENEWAL_LEAD_DAYS = 60
RENEWAL_WINDOW_DAYS = 14


def renewal_task_dates(end_date: date, today: date) -> tuple[date, date] | None:
    """(start, due) for a renewal task, or None when the policy has already ended."""
    if end_date < today:
        return None
    lead_due = end_date - timedelta(days=RENEWAL_LEAD_DAYS)
    if lead_due >= today:
        start = max(lead_due - timedelta(days=RENEWAL_WINDOW_DAYS), today)
        return start, lead_due
    # The policy was added inside the 60-day window: do not create a task that is due
    # (and overdue tomorrow) on the day it appears. Use the start of the 14-day red zone,
    # or the policy end date when less than 14 days remain.
    red_zone_start = end_date - timedelta(days=RENEWAL_WINDOW_DAYS)
    due = red_zone_start if red_zone_start > today else end_date
    return today, due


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
