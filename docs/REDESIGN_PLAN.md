# Redesign plan — insurance-agent CRM (agreed 2026-11-18)

> **Исторический документ.** План раннего редизайна; часть пунктов уже сделана, статусы и названия этапов
> устарели. Актуальная воронка — 7 этапов + архив, см. `README.md`, `docs/SESSION_START.md` и Wiki.

The owner reviewed three references (AgencyZoom, HawkSoft, EZLynx in `1.txt`) and the target structure
(`2.pdf`: Customer 360°, policy drawer, UX patterns), then approved the plan with three decisions:

1. the client card is rebuilt **as in the reference** — a full three-column Customer 360° page, not a
   widened modal;
2. **one automatic task per request**: created with the request, completed or dismissed in one click, and
   closed automatically when the request reaches a final status. «Отказ клиента» stays a separate request
   action;
3. **renewals at 60/30/14 days** with a separate «Продления» page.

This document is the working agreement. New sessions continue from it; each stage is a separate
`feature/<stage>` branch with tests, a log step and a report to the owner.

## What we take from the references

- Client → objects (vehicles, realty, people) → policies as the data hierarchy.
- Customer 360°: sticky header (identity, KPI, one-click communication), left = static profile/assets/scans,
  centre = active policies + next step + unified timeline, right = coverage gap, quotes, notes, quick actions.
- Policy as a life cycle, not a one-off sale: term progress, renewals, payments, commission, files.
- Policy drawer with an action bar: renew, send to client, endorse/change, claim.
- One-click actions and click-to-copy for phones, passport, VIN, policy numbers.
- Ctrl+K search across clients, vehicles, policy numbers and plates (partly exists).

## What we deliberately do not copy now

- Separate sales and service pipelines — overkill for a single agent.
- Gamification, automatic SMS/email campaigns, multi-insurer instant quoting — need external services.
- OCR / PDF parsing — a separate decision about privacy and cost; until then, manual entry and scans.

## Stages

### Stage 1 — request → task (done, step 47; wording fixed in step 48)

- Every new request gets exactly one task «Взять в работу: <заявка>», due the next day, linked to the
  client and the request. No manual linking.
- A new task can be **taken into work** or **cancelled** in one click, on the tasks page, in the task
  dialog and in the request dialog. Taking it into work keeps it in the active list and moves the request
  out of the draft state; completing it closes it; cancelling keeps the record as cancelled.
- A request moving to `issued`, `refused` or `cancelled` closes its active automatic task.
- The manual «+ Задача» step inside the request is gone; manual tasks remain for work not tied to a request.
- Tests: `tests/test_request_auto_task.py`, `tests/test_tasks_page.py`.

### Stage 1b — request statuses (done, step 50)

The owner's target list for a policy request: **Черновик → На расчете → Ожидает документы / На проверке →
Андеррайтинг → Ожидает оплату → Полис выпущен**, plus final **Отклонена** / **Отменена**.

New codes and the mapping from the current ones (the data migration rewrites requests and status history):

| New label | New code | Old code(s) |
|---|---|---|
| Черновик | `draft` | `new` |
| На расчете | `calculating` | `calculation` |
| Ожидает документы | `awaiting_documents` | `data_collection` |
| Андеррайтинг | `underwriting` | — (new state) |
| Ожидает оплату | `awaiting_payment` | `offer_sent`, `awaiting_decision`, `issuance` |
| Полис выпущен | `issued` | `issued` |
| Отклонена | `refused` | `refused` |
| Отменена | `cancelled` | `cancelled` |

Rules to keep: `issued` is set **only** by recording a policy; from `issued` only `cancelled`; `refused` and
`cancelled` are terminal; `awaiting_payment` requires a quote actually sent to the client; taking the
automatic request task into work moves `draft` → `calculating`. Documents/underwriting are optional
branches. This stage also updates the pipeline columns, dashboard buckets, request dialog labels and the
history mapping.

### Stage 2 — Customer 360° page (done, step 51 — first version)

Replace the long client modal with a page `/clients/{client_id}`:

- **sticky header**: name/initials, loyalty/status, premium total, active policies, commission, phone and
  one-click WhatsApp/Telegram/call, «Изменить данные»;
- **left column (25 %)**: personal data, contacts, passport, driver licence, objects (vehicles/realty),
  scan thumbnails — values copy on click;
- **centre (50 %)**: active policy tiles with term progress (green → yellow at 45 days → red at 14),
  collapsed archive, «Следующее действие» (the open request task), unified timeline with filters
  (tasks / requests / policies / documents / payments);
- **right column (25 %)**: coverage checklist, active quotes, agent notes, quick actions.

The first version (step 51) is live: sticky header, three columns, policy tiles, next step, timeline,
coverage and quotes; editing still opens the full dialog. Follow-ups: per-block edit drawers, agent notes and
one-click actions that create a request/quote from the coverage checklist.

Acceptance: all links that open a client (`/clients?open=…` from search, tasks, policies, documents) land
on the new page; no field is lost; tests + screenshots in all four themes at 1280 px and a narrow PC window
(~1000 px). The CRM is a local Windows application; phone and tablet widths are not a target.

### Stage 3 — policy drawer + renewals (done, step 56 — first version)

- Policy drawer (slide-over 60–70 %): number with copy, insurer, status, period; actions «Продлить в 1
  клик», «Отправить клиенту», «Внести изменения», «Убыток»; premium, commission, payment; files.
- «Продлить в 1 клик» creates a new request with copied client/vehicle data and the automatic task.
- `/renewals`: policies ending in 60/30/14 days as a tracker with flags and one-click «Продлить» /
  «Отложить» / «Не продлевать»; the existing 30-day renewal task becomes part of it.
- Start on existing fields; payment schedule and policy files can follow as a smaller step.

### Stage 4 — timeline, notes, message templates (done, steps 58–61)

Delivered in four steps:

- **Agent notes** (step 58): free-form notes in the client card, pinned first, with edit/delete and their own
  events in the timeline (`client_notes`, migration `0036_client_notes`).
- **Message templates** (step 59): templates with `{{placeholders}}`, three seeded texts (renewal, documents,
  payment), a templates page (`/settings/templates`) and a «Написать клиенту» drawer that renders the text from
  the chosen client/policy/request, opens WhatsApp or Telegram and records the send in the timeline
  (`message_templates`, `sent_messages`, migration `0037_message_templates`).
- **Per-block editing drawers** (step 60): personal data and passport, address, driver licence and vehicle are
  edited on the card through the existing APIs; a passport or vehicle change while active policies exist offers
  to create the endorsement task.
- **Timeline filters** (step 61): «Все / Заявки / Полисы / Задачи / Документы / Заметки / Сообщения» above the
  unified timeline.

Cascading alerts are limited to the passport/vehicle case agreed here; nothing is created without the agent's
confirmation.

### Stage 5 — OCR / PDF import (decision required)

Only after the owner chooses between a paid external service (client data leaves the PC) and a local
library (slower, heavier). Until then, scans and manual entry.

## Order and status

| Stage | Content | Status |
|---|---|---|
| 1 | Request → automatic task, one-click take/cancel | done (steps 47–48) |
| 1b | Request statuses per the owner's list + data migration | done (step 50) |
| 2 | Customer 360° page (editing still in the full dialog) | done (step 51) |
| 3 | Policy drawer + renewals 60/30/14 | done (step 56) |
| 4 | Timeline filters, notes, message templates, per-block editing | done (steps 58–61) |
| 5 | OCR / PDF import | needs owner decision |
| — | Automation for the local n8n: import profiles, API token, event journal, daily summary | done (steps 62–65) |

Every stage ends with local checks (`pytest`, Ruff, `node --check`), a development-log step, a merge into
`fork-main`, a push, green CI and a short report in Russian.
