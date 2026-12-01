"""Read-only JSON feeds for n8n scenarios that do not change any data.

«Контроль продлений» polls the 60/30/14 renewal tracker and marks which policies already have an open
renewal task, so the workflow can remind about the ones without. «Эскалация просрочек» lists tasks that
have been overdue for at least N days. Dates and money keep the same text forms as the rest of the API.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Task
from .analytics import money
from .renewals import RENEWAL_WINDOW_DAYS, list_renewal_candidates
from .tasks import ACTIVE_TASK_STATUSES

DEFAULT_ESCALATION_DAYS = 2
MAX_WINDOW_DAYS = 365


def renewal_feed(session: Session, *, window_days: int = RENEWAL_WINDOW_DAYS, today: date | None = None) -> dict[str, Any]:
    """Renewals due within the window, with a flag for policies that already have a renewal task."""
    reference = today or date.today()
    if not 1 <= window_days <= MAX_WINDOW_DAYS:
        raise ValueError("Окно должно быть от 1 до 365 дней.")
    rows = list_renewal_candidates(session, today=reference, window_days=window_days)
    open_tasks = {
        (task.policy_id or task.request_id): task.id
        for task in session.scalars(
            select(Task).where(
                Task.status == "open",
                Task.task_type == "renewal",
            )
        ).all()
    }
    items = []
    for row in rows:
        task_id = open_tasks.get(row.policy_id) or open_tasks.get(row.request_id)
        items.append(
            {
                "policy_id": row.policy_id,
                "client_id": row.client_id,
                "client_name": row.client_name,
                "insurer_name": row.insurer_name,
                "product_name": row.product_name,
                "policy_number": row.policy_number,
                "vehicle_name": row.vehicle_name,
                "end_date": row.end_date.isoformat(),
                "days_left": row.days_left,
                "bucket": row.bucket,
                "premium": row.premium_text,
                "is_external": row.is_external,
                "request_id": row.request_id,
                "has_renewal_task": task_id is not None,
                "renewal_task_id": task_id,
            }
        )
    return {
        "today": reference.isoformat(),
        "window_days": window_days,
        "counts": {str(value): sum(1 for item in items if item["bucket"] == value) for value in (14, 30, 60)},
        "total_premium": money(sum((row.premium_amount for row in rows), start=0) or 0),
        "items": items,
        "without_task": [item for item in items if not item["has_renewal_task"]],
    }


def overdue_tasks_feed(
    session: Session, *, days: int = DEFAULT_ESCALATION_DAYS, limit: int = 200, today: date | None = None
) -> dict[str, Any]:
    """Open/in-progress tasks overdue by at least `days` days, oldest first."""
    reference = today or date.today()
    if days < 1:
        raise ValueError("days должно быть не меньше 1.")
    horizon = reference - timedelta(days=days)
    tasks = session.scalars(
        select(Task)
        .where(
            Task.status.in_(ACTIVE_TASK_STATUSES),
            Task.due_date <= horizon,
        )
        .order_by(Task.due_date.asc())
        .limit(limit)
    ).all()
    items = []
    for task in tasks:
        items.append(
            {
                "task_id": task.id,
                "title": task.title,
                "client_id": task.client_id,
                "client_name": getattr(task.client, "last_name", None)
                and " ".join(
                    part
                    for part in (task.client.last_name, task.client.first_name, task.client.middle_name)
                    if part
                )
                or getattr(task.client, "organization_name", None),
                "request_id": task.request_id,
                "request_title": task.request.title if task.request else None,
                "status": task.status,
                "task_type": task.task_type,
                "due_date": task.due_date.isoformat(),
                "overdue_days": (reference - task.due_date).days,
            }
        )
    return {
        "today": reference.isoformat(),
        "days": days,
        "count": len(items),
        "items": items,
    }
