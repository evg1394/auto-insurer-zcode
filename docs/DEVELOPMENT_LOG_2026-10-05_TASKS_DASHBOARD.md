# Development log — Dashboard + Tasks

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Decision
The CRM home page is now the operational dashboard rather than the client list. The client list is available at `/clients`.

The client list also gets a row-level `Действия` menu with the intended actions: open client, create task, new application, policies, history and documents. Future actions remain disabled until their domains exist.

## Task model
Tasks are first-class CRM records with:

- client association;
- title/description;
- task type;
- start date and due date;
- status;
- annual recurrence;
- completion timestamp;
- recurrence baseline dates;
- a flag indicating that the current schedule was manually edited.

## Smart annual recurrence
A normal annual task is recreated by calendar year, not by adding 365 days. `29 February` moves to `28 February` in a non-leap year.

For an unedited renewal task such as:

`30.03.2025 -> 30.04.2025`

completion creates:

`30.03.2026 -> 30.04.2026`

The original schedule is stored separately from the current schedule. If a user manually changes the task dates, completing it does not silently choose a new schedule. The UI asks whether the next task should follow the original schedule or repeat the manually edited dates one calendar year later.

This is intentionally a generic foundation. When policies are implemented, renewal tasks should become policy-aware and calculate their dates from the actual new policy end date rather than from a task alone.

## Implemented

- Alembic `0005_tasks` creates the tasks table.
- Alembic `0006_task_schedule_baseline` preserves original recurrence dates.
- SQLAlchemy `Task` model.
- Task schemas and validation.
- Task service with annual recurrence and manual-edit detection.
- `/api/tasks` CRUD/complete endpoints.
- Dashboard with operational counters and task list.
- New-task modal.
- Completion flow with manual-schedule confirmation.
- Client page action menu.
- README updated.
- Recurrence unit tests added.

## Verification required on Windows
After pulling the branch:

```powershell
cd D:\AutoInsurer\auto-insurer
git pull
.\.venv\Scripts\Activate.ps1
python -m alembic upgrade head
pytest
auto-insurer
```

Then verify:

1. `/` opens Dashboard.
2. `/clients` still opens the working client page.
3. Create a task and verify it appears on the dashboard.
4. Create an annual task with dates `30.03.2025 -> 30.04.2025`; close it and verify the next task is `30.03.2026 -> 30.04.2026`.
5. Edit the dates manually; close the task and verify the confirmation dialog offers original vs current schedule.
6. From a client row, open `Действия -> Создать задачу` and verify the client is preselected.
