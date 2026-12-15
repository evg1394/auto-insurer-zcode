# Development log — 2026-10-05 — task UX feedback

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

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

## Follow-up verification: two additional UX bugs

The next manual check found two concrete presentation/logic issues:

1. The `Ближайшие задачи` panel included overdue tasks. This was incorrect because an overdue task is no longer upcoming.
2. The client-row action dropdown was rendered under table/page layers and was therefore visually clipped/hidden.

## Follow-up fixes

- The Dashboard upcoming list now filters tasks to `due_date >= today` before sorting and displaying the nearest tasks. Overdue tasks remain in the attention list and overdue metric, but never appear in the upcoming panel.
- The client action menu now uses a high stacking layer and fixed positioning calculated from the clicked button's viewport coordinates. It also repositions on scroll/resize and flips above the button when there is insufficient space below.
- The client content card no longer clips the action dropdown.

## Product direction confirmed

Tasks are a first-class operational object. A client should expose their current tasks, while the dashboard should expose tasks by urgency. The eventual policy/renewal layer should continue to use tasks, but recurrence should ultimately derive from actual policy dates rather than from arbitrary task dates.

## Next UX checkpoint

After pulling the latest change, manually verify:

1. `Ближайшие задачи` contains no overdue tasks.
2. The client `⋮` action menu appears above the page/table and remains attached to the clicked client.
3. The menu closes when clicking elsewhere.
4. Existing task/client behavior remains intact.
5. No database migration is required for these UI-only fixes.


## Follow-up verification: dropdown/overflow problem

The attempted fixed-position action dropdown still produced full-page horizontal and vertical scrollbars and placed the menu off-screen. The product decision is now to remove the dropdown rather than spend more time on fragile overflow/positioning behavior.

Implemented response:

- client row actions are now a stable 2 x 3 button grid;
- active buttons: Открыть, Задача;
- future buttons are disabled until the corresponding domains exist;
- Задач: N next to the client name is now clickable and opens the dedicated client-task dialog directly;
- no action popover is used by the client list anymore;
- Dashboard upcoming tasks exclude tasks whose due date is already before today.

## Client tasks dialog UX refinement

Manual verification confirmed that the dedicated client-tasks dialog is clear except for a redundant bottom-right «Закрыть» button: the dialog already has a top-right × and each task has its own «Закрыть» action. The redundant bottom button was removed. The top-right × is now explicitly labelled as closing the window.


## Task detail dialog follow-up UX fix

Manual verification found that opening a task from the client-task dialog left the client-task dialog visually in front of the task detail dialog. The task detail dialog also lacked horizontal padding around the comment block and bottom action buttons.

Implemented response:

- when a task is opened from the client-task dialog, that list dialog is temporarily hidden;
- closing the task detail restores the client-task dialog;
- task detail content and bottom actions now have consistent horizontal/bottom spacing;
- task-level completion actions use the verb «Завершить»; «Закрыть окно» is reserved for closing the detail dialog itself;
- completion confirmations now use «Задача завершена» wording.


## Task action/type terminology cleanup

Manual verification clarified two labels in the client-task UI:

- The button next to a task in the client-task list is an action that completes the task, not a dialog-close action, so it is now labeled «Завершить».
- Internal task type values remain machine-readable (`general`, `renewal`, `follow_up`), but the task detail view now shows Russian user-facing labels: «Обычная», «Пролонгация», «Связаться с клиентом».


## 2026-10-05 — task UI regression fixed

A regression in `task-ui.js` inserted a literal `\\n` token into the JavaScript source after `formatDate`, making the whole task UI script fail to parse. As a result, task badges on client names, dashboard metric filters, task dialogs and client-card task sections stopped initializing together. The stray token was removed and the remaining client-card task action was normalized from `Закрыть` to `Завершить`.


## 2026-10-05 — task actions: edit and delete

The task detail dialog now exposes three task actions: «Редактировать», «Удалить» and «Завершить». Editing reuses a dedicated task form and supports changing title, client, dates, type, recurrence and comment; the existing service logic marks changed dates as manually edited for annual recurrence. Deletion is a separate DELETE API operation with a browser confirmation and removes only the selected task.

A future Gantt planning view was added to the backlog as GitHub issue #2. The list/dashboard remains the primary operational task workflow; Gantt should be implemented later, after task grouping/dependencies/milestones make timeline planning materially useful.


## 2026-10-05 — clickable upcoming tasks

The «Ближайшие задачи» dashboard block is now clickable at the task-row level. It has no task action buttons; clicking a row opens the existing task detail dialog.


## 2026-10-05 — vehicle foundation slice

Started the next domain slice after tasks: reusable vehicle records linked to client cards. Added dedicated `vehicles` table, migration 0007, API/service CRUD (archive on delete), vehicle validation, and a vehicle section in the client card. The first slice keeps legal insurance roles out of the vehicle record; owner/driver/policyholder roles will be attached to requests/policies later.
