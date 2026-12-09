# Dashboard and Smart Task Recurrence

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Purpose

The CRM should open on an operational dashboard rather than the client directory. The dashboard is a working cockpit, not a statistics page.

## Dashboard

Primary navigation should become:

- Dashboard
- Clients
- Requests
- Tasks
- Policies
- Documents

Future sections may include Calendar, Communications and AI assistant.

The dashboard should prioritize actionable information:

1. Overdue tasks.
2. Tasks due today.
3. Upcoming renewals.
4. Requests awaiting client decision.
5. Requests awaiting documents/payment/provider response.
6. Recent clients/requests.

Quick actions should include:

- New client
- New request
- New task

Avoid decorative charts in the first implementation. Every dashboard block should answer "what do I need to do now?" and provide a direct path to the relevant client/request/task.

## Client row actions

The client list should expose an `Actions` menu. Initial menu items:

- Open client
- New request
- Create task
- Policies
- History
- Documents

Items whose target domain is not implemented yet may be disabled or route to a clear placeholder. The menu is a navigation affordance and should not require all target modules to exist immediately.

## Task model

Tasks are first-class operational records and may relate to a client, request, policy or renewal.

The initial fields are:

- id
- client_id (nullable)
- request_id (nullable)
- policy_id (nullable)
- renewal_id (nullable)
- title
- description
- status
- priority
- start_at
- due_at
- completed_at
- created_at
- updated_at

`start_at` is intentionally separate from `due_at`. Insurance renewal work commonly starts weeks before the policy expires.

## Smart recurring tasks

Do **not** model renewal tasks as a blind `+365 days` recurrence. Calendar arithmetic must be explicit because leap years and changed policy dates matter.

A task can have a recurrence/schedule definition. For renewal work, the preferred mode is **relative to the policy end date**.

Example:

- policy end: 30.04.2025
- task start offset: -1 calendar month
- task due offset: 0 calendar days
- resulting task: 30.03.2025 → 30.04.2025

When the task is completed and the user chooses `Create next renewal task`, the CRM calculates the next occurrence from the relevant policy/renewal anchor date rather than simply adding 365 days:

- next policy end: 30.04.2026
- start: 30.03.2026
- due: 30.04.2026

This is preferable to `+365 days` because a one-year insurance period is a calendar concept, not necessarily 365 days.

### Manual edits

A task must remember whether its generated dates were manually overridden.

Recommended behavior:

- If the task still uses its generated schedule, `Create next` uses the recurrence definition and current policy/renewal anchor.
- If the user manually changed the dates, the task is marked `schedule_overridden = true` and the UI does **not** silently pretend the original recurrence is still exact.
- On completion of an overridden task, the user gets an explicit choice:
  - `По исходному графику` — calculate from the recurrence rule/insurance period.
  - `Повторить текущие сроки через год` — preserve the manually chosen offsets and move them to the next calendar year.
  - `Настроить` — edit the next task dates before creation.

The normal renewal workflow should require one click when dates were not manually changed.

## Why this design

The important abstraction is not "repeat this task every 365 days". It is:

> repeat this operational action relative to the business event that caused it.

For insurance, the business anchor is usually the policy expiration date. The same mechanism can later support other schedules, for example:

- contact client 14 days before policy expiry;
- request mortgage documents 30 days before renewal;
- remind client 3 days after an offer is sent;
- follow up 2 days after a payment request.

This makes recurring tasks useful beyond annual insurance policies.

## Completion UX

When completing a task with a recurrence definition, the completion dialog should show a concrete preview instead of hiding the calculation:

`Задача выполнена.`

`Создать следующую?`

`30.03.2026 → 30.04.2026`

`[Создать следующую] [Не создавать] [Изменить сроки]`

For a standard renewal task this should be the fastest path.

## Future implementation notes

The recurrence rule should be stored as structured data, not as free-form text. A first implementation can use fields such as:

- recurrence_type: `none | annual_calendar | relative_to_policy_end | relative_to_request_event`
- start_offset_months
- start_offset_days
- due_offset_months
- due_offset_days
- schedule_overridden

If recurrence requirements become more complex, the rule can move to a dedicated `task_recurrences` table. Do not add a general-purpose calendar recurrence engine until actual workflows require it.

## Relationship to renewals

A renewal is a business process; a task is an action inside that process. The recurring task should therefore point to the renewal/policy context rather than being the source of truth for the insurance period.

When a new policy is issued, its dates become the new source of truth. The next renewal task should be generated from the new policy end date.

This separation is important for cases where a policy is cancelled, shortened, extended or replaced: the CRM should not continue blindly creating tasks from an obsolete task chain.
