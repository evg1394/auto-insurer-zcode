# Development log — 2026-10-07 — dashboard/request creation fixes

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## User-observed issues
- Dashboard metric clicks changed the main task block, producing duplicate or empty sections alongside the dedicated «На сегодня» / «Следующие 7 дней» blocks.
- «+ Новая заявка» on the dashboard navigated to /clients?newRequest=1 instead of opening the request flow in place.
- Request creation was broken by a JavaScript issue: prepareNewRequestForClient() used await without being declared async.
- When creating a request from the global flow, insurance phone/email were not reliably populated because the client preparation flow was broken.

## Changes
- Extracted the request modal into src/auto_insurer/web/templates/request_modal.html and reused it on both clients and dashboard pages.
- Dashboard «+ Новая заявка» now opens the request modal directly.
- Global request creation starts with client selection; selecting the client runs the same preparation path as creation from a client row, including insurance contacts and vehicle loading.
- Fixed prepareNewRequestForClient() to be asynchronous.
- After saving a request from the dashboard, the dashboard reloads; from a client card, the client card is reopened/refreshed.
- Dashboard metric cards are counters only; their old click-to-filter behavior was disabled so they no longer mutate the dedicated task sections.

## Verification
Before manual browser verification run:
```
git pull
pytest -q
.venv\Scripts\python -m ruff check .
```
Then press **CTRL+F5** in the browser.
