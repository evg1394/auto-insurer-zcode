"""The «Задачи» page: the whole task notebook in one list with filters.

The dashboard shows the day's picture (what is overdue, today, the next seven days) and only tasks that
need attention. This page is the full list an agent can search and filter: every open or completed task,
by type and by due-date window, with links to the client and the request.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from .task_dependencies import dependency_links
from .tasks import list_tasks, task_counts

STATUS_LABELS = {
    "open": "Новая",
    "in_progress": "В работе",
    "completed": "Выполнена",
    "cancelled": "Отменена",
}
TYPE_LABELS = {
    "request": "По заявке",
    "general": "Обычная",
    "renewal": "Пролонгация",
    "follow_up": "Связаться с клиентом",
}
STATUS_OPTIONS = (
    ("active", "Активные"),
    ("open", "Новые"),
    ("in_progress", "В работе"),
    ("completed", "Выполненные"),
    ("all", "Все задачи"),
)
PERIOD_OPTIONS = (
    ("all", "Любой срок"),
    ("overdue", "Просроченные"),
    ("today", "На сегодня"),
    ("week", "Следующие 7 дней"),
)
TYPE_OPTIONS = (
    ("request", "По заявке"),
    ("general", "Обычная"),
    ("renewal", "Пролонгация"),
    ("follow_up", "Связаться с клиентом"),
)
DEFAULT_LIMIT = 500


@dataclass(frozen=True)
class TaskFilter:
    status: str = "active"
    period: str = "all"
    task_type: str = ""
    q: str = ""

    @classmethod
    def from_query(
        cls, q: str = "", status: str = "active", period: str = "all", task_type: str = ""
    ) -> TaskFilter:
        statuses = {value for value, _ in STATUS_OPTIONS}
        periods = {value for value, _ in PERIOD_OPTIONS}
        types = {value for value, _ in TYPE_OPTIONS}
        return cls(
            status=status if status in statuses else "active",
            period=period if period in periods else "all",
            task_type=task_type if task_type in types else "",
            q=" ".join(q.split())[:120],
        )


@dataclass(frozen=True)
class TaskRow:
    id: Any
    title: str
    status: str
    task_type: str
    start_date: date
    due_date: date
    recurrence: str
    client_id: Any
    client_name: str | None
    request_id: Any
    request_title: str | None
    description: str | None
    days_left: int

    @property
    def status_label(self) -> str:
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def type_label(self) -> str:
        return TYPE_LABELS.get(self.task_type, self.task_type or "Обычная")

    @property
    def is_new(self) -> bool:
        return self.status == "open"

    @property
    def is_in_progress(self) -> bool:
        return self.status == "in_progress"

    @property
    def is_active(self) -> bool:
        return self.status in {"open", "in_progress"}

    @property
    def is_overdue(self) -> bool:
        return self.is_active and self.days_left < 0

    @property
    def is_today(self) -> bool:
        return self.is_active and self.days_left == 0

    @property
    def recurrence_label(self) -> str:
        return " · ежегодно" if self.recurrence == "annually" else ""

    @property
    def days_text(self) -> str:
        if self.days_left < 0:
            return f"просрочено на {abs(self.days_left)} дн."
        if self.days_left == 0:
            return "срок сегодня"
        return f"осталось {self.days_left} дн."

    @property
    def client_url(self) -> str | None:
        return f"/clients?open={self.client_id}" if self.client_id else None

    @property
    def request_url(self) -> str | None:
        if self.request_id is None or self.client_id is None:
            return None
        return f"/requests/{self.request_id}"


@dataclass
class TaskDirectory:
    rows: list[TaskRow]
    filter: TaskFilter
    counts: dict[str, int] = field(default_factory=dict)
    shown: int = 0
    limited: bool = False
    today: date = field(default_factory=date.today)


KANBAN_COLUMNS = (("open", "Новые"), ("in_progress", "В работе"), ("completed", "Выполнено"))


@dataclass(frozen=True)
class TaskColumn:
    status: str
    label: str
    rows: list[TaskRow]


@dataclass
class TaskBoard:
    columns: list[TaskColumn]
    filter: TaskFilter
    counts: dict[str, int] = field(default_factory=dict)
    limited: bool = False
    today: date = field(default_factory=date.today)


GANTT_SCALES = (("day", "Дни"), ("week", "Недели"), ("month", "Месяцы"))
GANTT_STATUS_OPTIONS = (
    ("all", "Все"), ("completed", "Закрытые"), ("in_progress", "В работе"), ("open", "Открытые"),
)
GANTT_WINDOWS = {"day": 21, "week": 12, "month": 6}


@dataclass(frozen=True)
class GanttBucket:
    label: str
    days: int
    today: bool = False


@dataclass(frozen=True)
class GanttBar:
    row: TaskRow
    start: int  # 1-based day on the timeline
    span: int   # number of days the bar covers
    overrun: bool = False  # in progress and already past the planned due date


@dataclass(frozen=True)
class GanttLink:
    from_id: UUID  # the predecessor
    to_id: UUID    # the dependent task


@dataclass
class GanttBoard:
    bars: list[GanttBar]
    buckets: list[GanttBucket]
    total_days: int
    window_start: date
    window_end: date
    scale: str
    filter: TaskFilter
    counts: dict[str, int] = field(default_factory=dict)
    today: date = field(default_factory=date.today)
    prev_anchor: date | None = None
    next_anchor: date | None = None
    limited: bool = False
    links: list[GanttLink] = field(default_factory=list)


def _to_rows(tasks: list[dict], reference: date) -> list[TaskRow]:
    return [
        TaskRow(
            id=task["id"],
            title=task["title"],
            status=task["status"],
            task_type=task["task_type"],
            start_date=task["start_date"],
            due_date=task["due_date"],
            recurrence=task["recurrence"],
            client_id=task["client_id"],
            client_name=task["client_name"],
            request_id=task["request_id"],
            request_title=task["request_title"],
            description=task["description"],
            days_left=(task["due_date"] - reference).days,
        )
        for task in tasks
    ]


def _period_window(filters: TaskFilter, reference: date) -> tuple[date | None, date | None]:
    if filters.period == "overdue":
        return None, reference - timedelta(days=1)
    if filters.period == "today":
        return reference, reference
    if filters.period == "week":
        return reference, reference + timedelta(days=7)
    return None, None


def task_directory(
    session: Session,
    filters: TaskFilter | None = None,
    *,
    today: date | None = None,
    limit: int = DEFAULT_LIMIT,
) -> TaskDirectory:
    filters = filters or TaskFilter()
    reference = today or date.today()
    due_from, due_to = _period_window(filters, reference)
    statuses = None
    if filters.status == "active":
        statuses = ["open", "in_progress"]
    elif filters.status != "all":
        statuses = [filters.status]
    tasks = list_tasks(
        session,
        statuses=statuses,
        task_type=filters.task_type or None,
        due_from=due_from,
        due_to=due_to,
        query=filters.q,
        limit=limit,
    )
    return TaskDirectory(
        rows=_to_rows(tasks, reference),
        filter=filters,
        counts=task_counts(session, today=reference),
        shown=len(tasks),
        limited=len(tasks) >= limit,
        today=reference,
    )


def task_board(
    session: Session,
    filters: TaskFilter | None = None,
    *,
    today: date | None = None,
    limit: int = DEFAULT_LIMIT,
) -> TaskBoard:
    """The kanban view: the same notebook grouped by status. The columns are the status filter."""
    filters = filters or TaskFilter()
    reference = today or date.today()
    due_from, due_to = _period_window(filters, reference)
    tasks = list_tasks(
        session,
        statuses=[status for status, _ in KANBAN_COLUMNS],
        task_type=filters.task_type or None,
        due_from=due_from,
        due_to=due_to,
        query=filters.q,
        limit=limit,
    )
    rows = _to_rows(tasks, reference)
    grouped: dict[str, list[TaskRow]] = {status: [] for status, _ in KANBAN_COLUMNS}
    for row in rows:
        grouped.setdefault(row.status, []).append(row)
    return TaskBoard(
        columns=[
            TaskColumn(status=status, label=label, rows=grouped.get(status, []))
            for status, label in KANBAN_COLUMNS
        ],
        filter=filters,
        counts=task_counts(session, today=reference),
        limited=len(tasks) >= limit,
        today=reference,
    )


def _month_start(value: date) -> date:
    return value.replace(day=1)


def _add_months(value: date, months: int) -> date:
    index = value.month - 1 + months
    return date(value.year + index // 12, index % 12 + 1, 1)


def _gantt_window(
    scale: str, anchor: date | None, today: date
) -> tuple[date, date, list[GanttBucket]]:
    if scale == "day":
        start = anchor or (today - timedelta(days=3))
        count = GANTT_WINDOWS["day"]
        end = start + timedelta(days=count - 1)
        buckets = [
            GanttBucket(label=(start + timedelta(days=index)).strftime("%d.%m"), days=1,
                        today=(start + timedelta(days=index)) == today)
            for index in range(count)
        ]
    elif scale == "week":
        base = anchor or (today - timedelta(weeks=2))
        start = base - timedelta(days=base.weekday())
        count = GANTT_WINDOWS["week"]
        end = start + timedelta(weeks=count) - timedelta(days=1)
        buckets = [
            GanttBucket(
                label=(start + timedelta(weeks=index)).strftime("%d.%m"),
                days=7,
                today=start + timedelta(weeks=index) <= today < start + timedelta(weeks=index + 1),
            )
            for index in range(count)
        ]
    else:
        base = anchor or _add_months(_month_start(today), -1)
        start = _month_start(base)
        count = GANTT_WINDOWS["month"]
        end = _add_months(start, count) - timedelta(days=1)
        buckets = []
        for index in range(count):
            first = _add_months(start, index)
            following = _add_months(start, index + 1)
            buckets.append(
                GanttBucket(
                    label=first.strftime("%m.%Y"),
                    days=(following - first).days,
                    today=first.year == today.year and first.month == today.month,
                )
            )
    return start, end, buckets


def _shift_anchor(scale: str, window_start: date, direction: int) -> date:
    if scale == "day":
        return window_start + timedelta(days=GANTT_WINDOWS["day"] * direction)
    if scale == "week":
        return window_start + timedelta(weeks=GANTT_WINDOWS["week"] * direction)
    return _add_months(window_start, GANTT_WINDOWS["month"] * direction)


def task_gantt(
    session: Session,
    filters: TaskFilter | None = None,
    *,
    scale: str = "week",
    anchor: date | None = None,
    gstatus: str = "all",
    today: date | None = None,
    limit: int = DEFAULT_LIMIT,
) -> GanttBoard:
    """The planning timeline: tasks as bars between their start and due dates on a day/week/month scale.

    «Все / Закрытые / В работе / Открытые» filters the rows. A task in progress whose due date has passed
    keeps its bar open up to today, so it visibly grows every day until it is completed.
    """
    filters = filters or TaskFilter()
    reference = today or date.today()
    scale = scale if scale in {code for code, _ in GANTT_SCALES} else "week"
    gstatus = gstatus if gstatus in {code for code, _ in GANTT_STATUS_OPTIONS} else "all"
    window_start, window_end, buckets = _gantt_window(scale, anchor, reference)
    tasks = list_tasks(
        session,
        statuses=None if gstatus == "all" else [gstatus],
        task_type=filters.task_type or None,
        query=filters.q,
        limit=limit,
    )
    rows = _to_rows(tasks, reference)
    bars: list[GanttBar] = []
    for row in rows:
        overrun = row.status == "in_progress" and row.due_date < reference
        effective_due = reference if overrun else row.due_date
        if row.start_date > window_end or effective_due < window_start:
            continue
        first_date = max(row.start_date, window_start)
        last_date = min(effective_due, window_end)
        start = (first_date - window_start).days + 1
        span = (last_date - first_date).days + 1
        bars.append(GanttBar(row=row, start=start, span=max(1, span), overrun=overrun))
    bars.sort(key=lambda bar: (bar.row.start_date, bar.row.due_date))
    links = [
        GanttLink(from_id=from_id, to_id=to_id)
        for from_id, to_id in dependency_links(session, [bar.row.id for bar in bars])
    ]
    return GanttBoard(
        bars=bars,
        buckets=buckets,
        total_days=(window_end - window_start).days + 1,
        window_start=window_start,
        window_end=window_end,
        scale=scale,
        filter=filters,
        counts=task_counts(session, today=reference),
        today=reference,
        prev_anchor=_shift_anchor(scale, window_start, -1),
        next_anchor=_shift_anchor(scale, window_start, 1),
        limited=len(tasks) >= limit,
        links=links,
    )
