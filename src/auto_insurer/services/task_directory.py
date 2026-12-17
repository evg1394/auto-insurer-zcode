"""The «Задачи» page: the whole task notebook in one list with filters.

The dashboard shows the day's picture (what is overdue, today, the next seven days) and only tasks that
need attention. This page is the full list an agent can search and filter: every open or completed task,
by type and by due-date window, with links to the client and the request.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import exists, or_, select
from sqlalchemy.orm import Session, aliased

from ..models import (
    Client,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RequestObject,
    RequestParticipant,
    Vehicle,
)
from .request_statuses import STATUS_LABELS as REQUEST_STATUS_LABELS
from .task_dependencies import dependency_links
from .tasks import list_tasks, task_counts

STATUS_LABELS = {
    "open": "Новая",
    "in_progress": "В работе",
    "completed": "Выполнена",
    "cancelled": "Отменена",
}
TYPE_LABELS = {
    "policy": "Оформление полиса",
    "renewal": "Продление",
    "follow_up": "Звонок",
    "greeting": "Поздравление",
    "general": "Другое",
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
    ("policy", "Оформление полиса"),
    ("renewal", "Продление"),
    ("follow_up", "Звонок"),
    ("greeting", "Поздравление"),
    ("general", "Другое"),
)
DEFAULT_LIMIT = 500

POLICY_STATUS = {
    "draft": "open",
    "awaiting_documents": "in_progress",
    "calculating": "in_progress",
    "quote_sent": "in_progress",
    "underwriting": "in_progress",
    "awaiting_payment": "in_progress",
    "issued": "completed",
    "won": "completed",
    "refused": "cancelled",
    "cancelled": "cancelled",
}

INSURANCE_TYPE_LABELS = {
    "osago": "ОСАГО",
    "kasko": "КАСКО",
    "mortgage": "Ипотечное страхование",
    "accident": "НС",
    "travel": "Путешествия",
    "property": "ИФЛ",
    "dms": "ДМС",
    "ifl": "ИФЛ",
    "vzr": "ВЗР",
    "other": "Страхование",
}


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
    is_policy: bool = False
    status_label_override: str | None = None
    policy_insurance_label: str | None = None
    completed_on: date | None = None

    @property
    def status_label(self) -> str:
        return self.status_label_override or STATUS_LABELS.get(self.status, self.status)

    @property
    def type_label(self) -> str:
        if self.is_policy:
            base = TYPE_LABELS["policy"]
            return f"{base} · {self.policy_insurance_label}" if self.policy_insurance_label else base
        return TYPE_LABELS.get(self.task_type, self.task_type or "Другое")

    @property
    def is_new(self) -> bool:
        return not self.is_policy and self.status == "open"

    @property
    def is_in_progress(self) -> bool:
        return self.status == "in_progress"

    @property
    def is_active(self) -> bool:
        return self.status in {"open", "in_progress"}

    @property
    def is_overdue(self) -> bool:
        return not self.is_policy and self.is_active and self.days_left < 0

    @property
    def is_today(self) -> bool:
        return not self.is_policy and self.is_active and self.days_left == 0

    @property
    def recurrence_label(self) -> str:
        return " · ежегодно" if self.recurrence == "annually" else ""

    @property
    def days_text(self) -> str:
        if self.is_policy:
            if self.days_left < 0:
                return f"срок прошёл {abs(self.days_left)} дн. назад"
            if self.days_left == 0:
                return "срок сегодня"
            return f"осталось {self.days_left} дн."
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

    @property
    def policy_url(self) -> str | None:
        return f"/requests/{self.id}" if self.is_policy else None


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
    overrun: bool = False  # the actual end is past the planned due date
    end_date: date | None = None

    @property
    def display_end(self) -> date:
        return self.end_date or self.row.due_date

    @property
    def tone(self) -> str:
        if self.row.status in ("open", "in_progress") and self.overrun:
            return "overdue"
        if self.row.status == "completed":
            return "completed"
        if self.row.status == "cancelled":
            return "cancelled"
        if self.row.status == "in_progress":
            return "in_progress"
        return "open"

    @property
    def effective_due(self) -> date:
        return self.display_end if self.row.status in ("open", "in_progress") and self.overrun else self.row.due_date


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
    today_position: float | None = None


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
            completed_on=_as_date(task.get("completed_at")),
        )
        for task in tasks
    ]


def _as_date(value: date | datetime | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return None


def _period_window(filters: TaskFilter, reference: date) -> tuple[date | None, date | None]:
    if filters.period == "overdue":
        return None, reference - timedelta(days=1)
    if filters.period == "today":
        return reference, reference
    if filters.period == "week":
        return reference, reference + timedelta(days=7)
    return None, None


def _client_name(client: Client | None) -> str | None:
    if client is None:
        return None
    if getattr(client, "client_type", "person") == "organization":
        return client.organization_name or "Без имени"
    name = " ".join(
        part for part in (client.last_name, client.first_name, client.middle_name) if part
    ).strip()
    return name or "Без имени"


def policy_rows(session: Session, filters: TaskFilter, reference: date) -> list[TaskRow]:
    if filters.task_type not in ("", "policy"):
        return []
    due_from, due_to = _period_window(filters, reference)
    rows: list[TaskRow] = []
    query = select(InsuranceRequest, Client).join(Client, InsuranceRequest.client_id == Client.id)
    if filters.q:
        pattern = f"%{filters.q}%"
        participant = aliased(Client)
        participant_match = exists(
            select(1)
            .select_from(RequestParticipant)
            .join(participant, participant.id == RequestParticipant.client_id)
            .where(
                RequestParticipant.request_id == InsuranceRequest.id,
                or_(
                    participant.last_name.ilike(pattern),
                    participant.first_name.ilike(pattern),
                    participant.middle_name.ilike(pattern),
                    participant.organization_name.ilike(pattern),
                ),
            )
        )
        vehicle_match = exists(
            select(1)
            .select_from(RequestObject)
            .join(InsuredObject, InsuredObject.id == RequestObject.insured_object_id)
            .join(Vehicle, Vehicle.id == InsuredObject.vehicle_id)
            .where(
                RequestObject.request_id == InsuranceRequest.id,
                or_(
                    Vehicle.make.ilike(pattern),
                    Vehicle.model.ilike(pattern),
                    Vehicle.registration_number.ilike(pattern),
                    Vehicle.vin.ilike(pattern),
                ),
            )
        )
        policy_match = exists(
            select(1)
            .select_from(IssuedPolicy)
            .where(
                IssuedPolicy.request_id == InsuranceRequest.id,
                IssuedPolicy.policy_number.ilike(pattern),
            )
        )
        conditions = [
            InsuranceRequest.title.ilike(pattern),
            InsuranceRequest.comment.ilike(pattern),
            Client.last_name.ilike(pattern),
            Client.first_name.ilike(pattern),
            Client.middle_name.ilike(pattern),
            Client.organization_name.ilike(pattern),
            participant_match,
            vehicle_match,
            policy_match,
        ]
        folded = filters.q.casefold()
        matching_types = [
            code
            for code, label in INSURANCE_TYPE_LABELS.items()
            if folded in label.casefold() or folded in code.casefold()
        ]
        if matching_types:
            conditions.append(InsuranceRequest.insurance_type.in_(matching_types))
        query = query.where(or_(*conditions))
    for request, client in session.execute(query).all():
        category = POLICY_STATUS.get(request.status, "open")
        if filters.status == "active":
            if category not in ("open", "in_progress"):
                continue
        elif filters.status != "all" and category != filters.status:
            continue
        insurance = INSURANCE_TYPE_LABELS.get(request.insurance_type, request.insurance_type)
        name = _client_name(client)
        title = request.title or f"{insurance} — {name or 'Без имени'}"
        created = request.created_at.date() if request.created_at else reference
        start = created
        due = request.start_date or request.end_date or created
        completed_on = _as_date(request.closed_at) if request.status in {
            "issued", "won", "refused", "cancelled"
        } else None
        if due_from and due < due_from:
            continue
        if due_to and due > due_to:
            continue
        rows.append(
            TaskRow(
                id=request.id,
                title=title,
                status=category,
                task_type="policy",
                start_date=start,
                due_date=due,
                recurrence="none",
                client_id=request.client_id,
                client_name=name,
                request_id=None,
                request_title=None,
                description=request.comment,
                days_left=(due - reference).days,
                is_policy=True,
                status_label_override=REQUEST_STATUS_LABELS.get(request.status, request.status),
                policy_insurance_label=insurance,
                completed_on=completed_on,
            )
        )
    return rows


def _policy_counts(session: Session, reference: date) -> dict[str, int]:
    counts = {
        "total": 0, "active": 0, "new": 0, "in_progress": 0, "completed": 0,
        "overdue": 0, "today": 0, "week": 0,
    }
    week_end = reference + timedelta(days=7)
    for request in session.scalars(select(InsuranceRequest)).all():
        category = POLICY_STATUS.get(request.status, "open")
        counts["total"] += 1
        if category in ("open", "in_progress"):
            counts["active"] += 1
        if category in counts:
            counts[category] += 1
        if category in ("open", "in_progress"):
            created = request.created_at.date() if request.created_at else reference
            due = request.start_date or request.end_date or created
            if due < reference:
                counts["overdue"] += 1
            elif due == reference:
                counts["today"] += 1
            elif due <= week_end:
                counts["week"] += 1
    return counts


def _combined_counts(session: Session, reference: date) -> dict[str, int]:
    counts = task_counts(session, today=reference)
    for key, value in _policy_counts(session, reference).items():
        counts[key] = counts.get(key, 0) + value
    return counts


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
    tasks = [] if filters.task_type == "policy" else list_tasks(
        session,
        statuses=statuses,
        task_type=filters.task_type or None,
        due_from=due_from,
        due_to=due_to,
        query=filters.q,
        limit=limit,
    )
    rows = _to_rows(tasks, reference) + policy_rows(session, filters, reference)
    rows.sort(key=lambda row: (row.due_date, row.start_date, row.title))
    limited = len(rows) >= limit
    rows = rows[:limit]
    return TaskDirectory(
        rows=rows,
        filter=filters,
        counts=_combined_counts(session, reference),
        shown=len(rows),
        limited=limited,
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
    tasks = [] if filters.task_type == "policy" else list_tasks(
        session,
        statuses=None if gstatus == "all" else [gstatus],
        task_type=filters.task_type or None,
        query=filters.q,
        limit=limit,
    )
    policy = policy_rows(
        session,
        TaskFilter(status="all", period="all", task_type=filters.task_type, q=filters.q),
        reference,
    )
    if gstatus != "all":
        policy = [row for row in policy if row.status == gstatus]
    rows = _to_rows(tasks, reference) + policy
    limited = len(rows) >= limit
    rows = rows[:limit]
    bars: list[GanttBar] = []
    for row in rows:
        if row.status in ("completed", "cancelled"):
            end_date = row.completed_on or row.due_date
        elif reference >= row.start_date:
            end_date = max(reference, row.due_date)
        else:
            end_date = row.due_date
        end_date = max(end_date, row.start_date)
        overrun = end_date > row.due_date
        if row.start_date > window_end or end_date < window_start:
            continue
        first_date = max(row.start_date, window_start)
        last_date = min(end_date, window_end)
        start = (first_date - window_start).days + 1
        span = (last_date - first_date).days + 1
        bars.append(
            GanttBar(row=row, start=start, span=max(1, span), overrun=overrun, end_date=end_date)
        )
    bars.sort(key=lambda bar: (bar.row.start_date, bar.row.due_date))
    links = [
        GanttLink(from_id=from_id, to_id=to_id)
        for from_id, to_id in dependency_links(
            session, [bar.row.id for bar in bars if not bar.row.is_policy]
        )
    ]
    total_days = (window_end - window_start).days + 1
    today_position = None
    if window_start <= reference <= window_end:
        today_position = ((reference - window_start).days + 0.5) / total_days * 100
    return GanttBoard(
        bars=bars,
        buckets=buckets,
        total_days=total_days,
        window_start=window_start,
        window_end=window_end,
        scale=scale,
        filter=filters,
        counts=task_counts(session, today=reference),
        today=reference,
        prev_anchor=_shift_anchor(scale, window_start, -1),
        next_anchor=_shift_anchor(scale, window_start, 1),
        limited=limited,
        links=links,
        today_position=today_position,
    )
