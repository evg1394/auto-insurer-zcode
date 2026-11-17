"""Small numbers for the client cards: active policies, requests in work, open tasks."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import InsuranceRequest, IssuedPolicy, Task
from ..schemas import ClientStatsRead

TERMINAL_REQUEST_STATUSES = {"issued", "refused", "cancelled"}
ACTIVE_POLICY_STATUSES = ("issued", "active")


def client_stats(session: Session, *, today: date | None = None) -> list[ClientStatsRead]:
    reference = today or date.today()
    policies = {
        client_id: (count, next_end)
        for client_id, count, next_end in session.execute(
            select(
                IssuedPolicy.client_id,
                func.count(),
                func.max(IssuedPolicy.end_date),
            )
            .where(
                IssuedPolicy.status.in_(ACTIVE_POLICY_STATUSES),
                IssuedPolicy.end_date >= reference,
            )
            .group_by(IssuedPolicy.client_id)
        ).all()
    }
    requests = {
        client_id: count
        for client_id, count in session.execute(
            select(InsuranceRequest.client_id, func.count())
            .where(InsuranceRequest.status.notin_(TERMINAL_REQUEST_STATUSES))
            .group_by(InsuranceRequest.client_id)
        ).all()
    }
    tasks = {
        client_id: count
        for client_id, count in session.execute(
            select(Task.client_id, func.count())
            .where(Task.status == "open", Task.client_id.is_not(None))
            .group_by(Task.client_id)
        ).all()
    }
    client_ids: set[UUID] = set(policies) | set(requests) | set(tasks)
    result = []
    for client_id in client_ids:
        policy_count, next_end = policies.get(client_id, (0, None))
        result.append(
            ClientStatsRead(
                client_id=client_id,
                policies_total=policy_count,
                next_policy_end=next_end,
                open_requests=requests.get(client_id, 0),
                open_tasks=tasks.get(client_id, 0),
            )
        )
    return sorted(result, key=lambda item: (-item.policies_total, str(item.client_id)))
