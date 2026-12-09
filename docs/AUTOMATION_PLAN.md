# Automation plan (stage 7)

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

Audit result: before stage 7 the CRM creates tasks only by hand or by the annual recurrence of a
completed task. No task is created from a business event. Reminders are the dashboard task lists.

## Rules
- Automatic tasks are ordinary tasks (visible, editable, deletable) linked to client and request.
- Every automation is **idempotent**: repeating the event never creates a second identical open task.
- An automation failure never blocks the user action that triggered it (the policy/offer is saved anyway; the problem is logged without personal data).
- Task types: `renewal` (policy renewal), `follow_up` (client decision).

## Steps
1. Policy recorded (status issued/active) → task «Продление полиса …» with the due date 30 days before the policy end date (never earlier than today); one per policy.
2. Offer marked «передано клиенту» → task «Узнать решение клиента» due in 2 days; one open per request.
3. Overview of automatic tasks on the dashboard («Требует внимания» already lists overdue tasks) — only if needed after use.
4. Per-automation switches: done (providers `auto_renewal_task`, `auto_follow_up_task` on the Интеграции page).
5. Later: background jobs, analytics.
