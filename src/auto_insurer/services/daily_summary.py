"""«Сводка дня»: what needs the agent today, in one place and as JSON for n8n.

The page and `GET /api/automation/daily` are built from the same data, so the owner and the automation see the
same numbers. Only local data is used; nothing is sent anywhere.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Client, InsuranceRequest
from .renewals import list_renewal_candidates
from .request_statuses import STATUS_LABELS, TERMINAL_STATUSES
from .tasks import list_tasks

STALLED_DAYS = 3
OPEN_TASK_STATUSES = ("open", "in_progress")


@dataclass(frozen=True)
class DailySummary:
    today: date
    overdue: list[dict[str, Any]]
    today_tasks: list[dict[str, Any]]
    renewals: list[Any] = field(default_factory=list)
    stalled: list[dict[str, Any]] = field(default_factory=list)

    @property
    def renewal_counts(self) -> dict[int, int]:
        counts = {14: 0, 30: 0, 60: 0}
        for row in self.renewals:
            if row.bucket in counts:
                counts[row.bucket] += 1
        return counts

    @property
    def counts(self) -> dict[str, int]:
        return {
            "overdue": len(self.overdue),
            "today": len(self.today_tasks),
            "renewals_14": self.renewal_counts[14],
            "renewals_30": self.renewal_counts[30],
            "renewals_60": self.renewal_counts[60],
            "stalled": len(self.stalled),
        }

    def as_text(self) -> str:
        counts = self.counts
        lines = [
            f"Сводка на {self.today:%d.%m.%Y}",
            f"Просрочено задач: {counts['overdue']}",
            f"Задач на сегодня: {counts['today']}",
            (
                "Продления: "
                f"до 14 дней — {counts['renewals_14']}, "
                f"до 30 — {counts['renewals_30']}, "
                f"до 60 — {counts['renewals_60']}"
            ),
            f"Заявок без движения больше {STALLED_DAYS} дней: {counts['stalled']}",
        ]
        if self.overdue:
            lines.append("")
            lines.append("Просрочено:")
            for task in self.overdue[:10]:
                lines.append(f"— {task['title']} (до {task['due_date']:%d.%m.%Y})")
        if self.today_tasks:
            lines.append("")
            lines.append("На сегодня:")
            for task in self.today_tasks[:10]:
                lines.append(f"— {task['title']}")
        if self.renewals:
            lines.append("")
            lines.append("Продления:")
            for row in self.renewals[:10]:
                lines.append(
                    f"— {row.insurer_name}: {row.client_name}, до {row.end_date:%d.%m.%Y} "
                    f"({row.days_left} дн.)"
                )
        return "\n".join(lines)

    def as_payload(self) -> dict[str, Any]:
        return {
            "today": self.today.isoformat(),
            "counts": self.counts,
            "text": self.as_text(),
            "overdue": [
                {
                    "id": str(task["id"]),
                    "title": task["title"],
                    "client_name": task.get("client_name"),
                    "due_date": task["due_date"].isoformat(),
                    "request_id": str(task["request_id"]) if task.get("request_id") else None,
                }
                for task in self.overdue
            ],
            "today_tasks": [
                {
                    "id": str(task["id"]),
                    "title": task["title"],
                    "client_name": task.get("client_name"),
                    "request_id": str(task["request_id"]) if task.get("request_id") else None,
                }
                for task in self.today_tasks
            ],
            "renewals": [
                {
                    "policy_id": str(row.policy_id),
                    "client_id": str(row.client_id),
                    "client_name": row.client_name,
                    "insurer_name": row.insurer_name,
                    "product_name": row.product_name,
                    "policy_number": row.policy_number,
                    "end_date": row.end_date.isoformat(),
                    "days_left": row.days_left,
                    "premium_text": row.premium_text,
                    "bucket": row.bucket,
                }
                for row in self.renewals
            ],
            "stalled": [
                {
                    "id": str(item["id"]),
                    "title": item["title"],
                    "client_name": item["client_name"],
                    "status": item["status"],
                    "status_label": item["status_label"],
                    "days": item["days"],
                }
                for item in self.stalled
            ],
        }


def _stalled_requests(
    session: Session, today: date, stalled_days: int = STALLED_DAYS
) -> list[dict[str, Any]]:
    cutoff = datetime.combine(today - timedelta(days=stalled_days), time.min, tzinfo=UTC)
    rows = session.execute(
        select(InsuranceRequest, Client)
        .join(Client, Client.id == InsuranceRequest.client_id)
        .where(
            InsuranceRequest.status.notin_(tuple(TERMINAL_STATUSES)),
            InsuranceRequest.updated_at < cutoff,
        )
        .order_by(InsuranceRequest.updated_at)
    ).all()
    result = []
    for request, client in rows:
        name = " ".join(
            part for part in (client.last_name, client.first_name, client.middle_name) if part
        ).strip()
        updated = request.updated_at
        days = (today - updated.date()).days if updated else stalled_days
        result.append(
            {
                "id": request.id,
                "title": request.title,
                "client_name": name or client.organization_name or "Без имени",
                "status": request.status,
                "status_label": STATUS_LABELS.get(request.status, request.status),
                "days": days,
            }
        )
    return result


def build_daily_summary(
    session: Session, *, today: date | None = None, stalled_days: int = STALLED_DAYS
) -> DailySummary:
    reference = today or date.today()
    tasks = list_tasks(session, statuses=list(OPEN_TASK_STATUSES), limit=300)
    overdue = sorted(
        (task for task in tasks if task["due_date"] < reference),
        key=lambda task: task["due_date"],
    )
    today_tasks = [task for task in tasks if task["due_date"] == reference]
    return DailySummary(
        today=reference,
        overdue=overdue,
        today_tasks=today_tasks,
        renewals=list_renewal_candidates(session, today=reference),
        stalled=_stalled_requests(session, reference, stalled_days),
    )
