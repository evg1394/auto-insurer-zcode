# Development log — 2026-10-07 — Task ↔ Request

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Implemented

The agreed semantic relationship between the operational Task and the insurance Request is now implemented on branch crm-foundation.

### Backend

- Migration 0017_task_request_link adds nullable tasks.request_id.
- Foreign key uses ON DELETE SET NULL.
- Task schemas expose request_id and request_title.
- Task service supports create/update/list by request.
- A task linked to a request inherits that request's primary CRM client when no client is supplied.
- A mismatched client/request combination is rejected.
- Annual recurring tasks preserve the Request relation when the next task is created.
- Added model/schema regression tests for the new relation.

### UI

- New task form can select a request after selecting a client.
- Task edit form can change the linked request.
- Task detail shows the linked request.
- Client/request pages load the shared task UI.
- Request detail now has a «Задачи заявки» section with linked tasks and a «+ Задача» action.
- Request creation itself still does not create a generic task.

## Product meaning

A Request is the insurance case; a Task is a concrete agent action. One Request may have many Tasks, while a Task may exist without a Request. The relation is optional and contextual, not a replacement for the Client relation.

The current MVP still allows hard deletion of Requests. Therefore tasks deliberately survive request deletion with their Request link cleared. When policy/history entities are introduced, request archival/cancellation semantics should replace destructive deletion where historical integrity requires it.

## Next verification

After pulling the branch, manually verify:

1. Create a Request and confirm no Task appears automatically.
2. Create a Task with that Request selected and confirm the Client is aligned automatically.
3. Open the Request and confirm the linked task appears under «Задачи заявки».
4. Open the task and confirm the Request is shown.
5. Edit the task and switch/remove the Request.
6. Delete a Request and confirm the linked Task remains, with no Request association.
7. Complete an annual task and confirm the recreated task keeps the same Request relation.
