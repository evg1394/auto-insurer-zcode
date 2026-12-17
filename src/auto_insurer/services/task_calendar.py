"""A month calendar of open tasks: what is planned for each day."""
from __future__ import annotations

import calendar as pycalendar
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from .task_directory import TaskFilter, policy_rows
from .tasks import list_tasks

MONTH_NAMES = (
    "Январь", "Февраль", "Март", "Апрель", "Май", "Июнь",
    "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь",
)
WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")
TASK_TYPE_LABELS = {
    "general": "Другое",
    "renewal": "Продление",
    "follow_up": "Звонок",
    "greeting": "Поздравление",
    "policy": "Оформление полиса",
}


@dataclass
class DayCell:
    day: date
    in_month: bool
    is_today: bool
    tasks: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class MonthView:
    month_start: date
    month_label: str
    weeks: list[list[DayCell]]
    prev_month: str
    next_month: str
    today: date
    task_count: int


def month_value(value: date) -> str:
    return f"{value.year:04d}-{value.month:02d}"


def parse_month(value: str | None, *, today: date | None = None) -> date:
    reference = today or date.today()
    if value:
        try:
            year, month = value.split("-")
            return date(int(year), int(month), 1)
        except (ValueError, TypeError):
            pass
    return date(reference.year, reference.month, 1)


def shift_month(value: date, months: int) -> date:
    index = value.year * 12 + (value.month - 1) + months
    year, month = divmod(index, 12)
    return date(year, month + 1, 1)


def build_month_view(
    month_start: date, tasks: list[dict[str, Any]], *, today: date | None = None
) -> MonthView:
    reference = today or date.today()
    by_day: dict[date, list[dict[str, Any]]] = {}
    for task in tasks:
        task.setdefault(
            "url",
            f"/requests/{task['id']}" if task.get("is_policy") else f"/tasks?task={task['id']}",
        )
        due = task.get("due_date")
        if isinstance(due, date):
            by_day.setdefault(due, []).append(task)
    for day_tasks in by_day.values():
        day_tasks.sort(key=lambda task: (task.get("status") != "open", task.get("title") or ""))
    weeks: list[list[DayCell]] = []
    for week in pycalendar.Calendar(firstweekday=0).monthdatescalendar(
        month_start.year, month_start.month
    ):
        weeks.append([
            DayCell(
                day=day,
                in_month=day.month == month_start.month,
                is_today=day == reference,
                tasks=by_day.get(day, []),
            )
            for day in week
        ])
    return MonthView(
        month_start=month_start,
        month_label=f"{MONTH_NAMES[month_start.month - 1]} {month_start.year}",
        weeks=weeks,
        prev_month=month_value(shift_month(month_start, -1)),
        next_month=month_value(shift_month(month_start, 1)),
        today=reference,
        task_count=sum(len(cell.tasks) for week in weeks for cell in week if cell.in_month),
    )


def calendar_overview(
    session: Session, *, month: str | None = None, today: date | None = None
) -> MonthView:
    reference = today or date.today()
    start = parse_month(month, today=reference)
    weeks = pycalendar.Calendar(firstweekday=0).monthdatescalendar(start.year, start.month)
    grid_start, grid_end = weeks[0][0], weeks[-1][-1]
    tasks = list_tasks(
        session,
        statuses=["open", "in_progress"],
        due_from=grid_start,
        due_to=grid_end,
        limit=1000,
    )
    if session is not None:
        policy = policy_rows(session, TaskFilter(status="active"), reference)
        tasks += [
            {
                "id": row.id,
                "title": row.title,
                "status": row.status,
                "due_date": row.due_date,
                "task_type": "policy",
                "client_name": row.client_name,
                "is_policy": True,
            }
            for row in policy
            if grid_start <= row.due_date <= grid_end
        ]
    return build_month_view(start, tasks, today=reference)
