# Development log — 2026-10-05 — task UX feedback

## User verification

The dashboard and client list were tested manually. The core task creation/completion flow worked, but the first dashboard iteration exposed a UX problem: tasks were presented as passive information.

## Problems identified

- Dashboard metric cards (`Просрочено`, `На сегодня`, `Ближайшие 7 дней`, `Открытые задачи`) were not interactive.
- A task could not be opened from the dashboard to inspect its details.
- Completing a task gave no visible confirmation; the page simply changed after the action.
- A client row did not make the existence of open tasks obvious.
- Opening a client card did not show the client's existing open tasks.
- There was no API filter for tasks by client.

## Implemented response

- Added `GET /api/tasks?client_id={id}` filtering.
- Added shared `task-ui.js` loaded into the local web pages.
- Dashboard metric cards now filter the visible task list and scroll to it.
- Dashboard tasks are clickable and open a detail dialog.
- Task completion now gives visible feedback; annual recurrence still uses the existing confirmation flow when manual schedule changes require a choice.
- Client rows show a visible `Задач: N` badge when open tasks exist.
- Client action menu gets `Задачи (N)` when applicable.
- Client cards now display open tasks and allow opening their details.
- Client task completion uses the same recurrence-aware completion API.

## Product direction confirmed

Tasks are a first-class operational object. A client should expose their current tasks, while the dashboard should expose tasks by urgency. The eventual policy/renewal layer should continue to use tasks, but recurrence should ultimately derive from actual policy dates rather than from arbitrary task dates.

## Next UX checkpoint

After pulling this change, manually verify:

1. Clicking each dashboard metric shows the expected subset of tasks.
2. Clicking a task opens its details.
3. Closing a task shows visible confirmation.
4. A manually edited annual task still opens the recurrence-choice dialog.
5. The client list shows `Задач: N` for clients with open tasks.
6. Opening a client shows the `Задачи клиента` section.
7. A client task can be opened and completed from the card.
