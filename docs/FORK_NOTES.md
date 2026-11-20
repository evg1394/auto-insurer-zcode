# Fork notes — this is now an independent project

Status: 2026-11-17. Read this together with `docs/AGENT_HANDOFF.md` (the product rules still apply).

## What this folder is

- This is the **fork**, an independent continuation of AutoInsurer CRM. It started from
  `evg1394/auto-insurer` branch `crm-foundation` at commit `22e026b` (2026-11-14) and develops on its own.
- Repository: https://github.com/evg1394/auto-insurer-fork, working branch `fork-main`.
- Local folder on the owner's PC: `D:\AutoInsurer\fork-auto-insurer` — a full copy with its own `.venv` and
  `.env`, safe to run and test without touching the owner's main working copy at
  `D:\AutoInsurer\auto-insurer`.
- `upstream` points at the original repository and is **read-only reference**. The original line is developed
  by another agent; there is no merging in either direction. Do not merge `upstream/*` here and do not push
  here to the original repository.

## Branches

- `fork-main` — the trunk of this project.
- `feature/<task>` for each piece of work, merged into `fork-main` after checks. Branch history is kept.

## Checks

GitHub Actions (`.github/workflows/ci.yml`) runs pytest, Ruff and `node --check` on every push to
`fork-main` and on every pull request. The same commands are handy locally before a merge:

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js, extension\*.js, extension\adapters\*.js) { node --check $f.FullName }
git diff --check
```

Two tests can fail on this PC for environment reasons and are not a regression:
`tests/e2e/test_extension_flow.py::test_extension_fills_page_and_delivers_offers` (port 8765 is used by the
running app) and `tests/test_request_status_history.py::test_migration_chain_renders_offline_sql` (Windows
console encoding in the child process). On Linux both pass, so CI is the reference there. The Node harnesses
(`test_elpolis_plan.py`, `test_pampadu_plan.py`) also fail without `PYTHONUTF8=1` on a cp1251 console, because
Python decodes the UTF-8 output of Node with the console code page; run local checks with
`$env:PYTHONUTF8='1'` and they pass.

Pushing a change to `.github/workflows/ci.yml` itself needs the GitHub CLI token to have the `workflow`
scope (`gh auth refresh -s workflow`); ordinary code pushes do not.

## Running it for a look

`start-crm.cmd` in this folder: starts PostgreSQL if needed, applies migrations, opens the CRM on port 8898 and
the browser. The manual command is the same app without the migration step:

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m uvicorn auto_insurer.api:app --port 8898
```

Then open http://127.0.0.1:8898. It uses the same local PostgreSQL as the main copy (same `.env`), so data is
shared, but the second instance does not disturb the first one on port 8765.

## Current state — 2026-11-19

- Branch `fork-main`, database revision `0041_policy_source`. `start-crm.cmd` runs
  `alembic upgrade head` on every start, so a checkout on this PC never meets an outdated schema.
- Done since the fork became independent (steps 32–65 in `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`):
  full-data backup and restore («Данные»), «Выход» with a graceful shutdown, the client card's policies and
  history blocks, search across clients/requests/policies with Ctrl+K, client cards with policy/request
  numbers, the `/analytics` page, commission (КВ) on policies and in analytics, scans of client documents,
  the real «Полисы» and «Документы» pages with filters, client/request links and scan downloads, two new
  themes («Тихий люкс», «Обсидиан и шампань»), a real «Задачи» page, automatic request tasks with one-click
  «Взять в работу / Отменить», the agent's request stages (Черновик … Ожидает оплаты … Полис выпущен)
  with the final labels «Отклонена агентом» / «Отменена клиентом», and the Customer 360° client page.
  Stage 4 (steps 58–61) added agent notes, message templates with WhatsApp/Telegram sending and a send log,
  per-block editing drawers on the client card with the endorsement warning, and timeline filters.
  Steps 62–65 added saved import column profiles, the automation API token and activity journal for the
  local n8n, the «Сводка дня» page and `GET /api/automation/daily` with an importable workflow example, and
  policy-linked tasks (including the renewal task) with a friendly duplicate-policy error. Step 66 added the
  client base export (CSV/XLSX, import-compatible columns) and the «Опасная зона» on `/settings/data` with
  bulk deletion and a full reset, each preceded by an automatic safety copy. Step 67 lets the agent add a
  policy a client brought from another agent: it is marked «внешний», tracked in coverage and renewals with a
  reminder task, and excluded from sales analytics. Steps 69–72 added policy editing/deleting, configurable
  refusal reasons with analytics, idempotency keys for n8n writes, and a month calendar of open tasks.
  Step 73 added two premium themes (Deep Emerald, Carbon & Electric Blue) and fixed the low-contrast «Выход»
  button in «Тихом люксе».
  The agreed redesign plan is in `docs/REDESIGN_PLAN.md`.
- Checks: 671 tests pass locally with `PYTHONUTF8=1` (one environment-only failure, see above), Ruff and
  `node --check` clean, GitHub Actions green.

Known limitations / debt:

- deleting a whole client leaves its scan files on disk (database rows cascade, files do not);
- the backup JSON contains no scan files — a restore on another machine needs `data/documents` copied too.

## Next tasks, in the owner's order

The owner confirmed n8n runs locally; the foundation is ready (token, event journal, daily summary).

1. Connect the n8n daily summary to Telegram using `docs/N8N_LLM_SCENARIOS.md` and
   `docs/n8n/daily-summary.workflow.json`.
2. Idempotency keys for write scenarios (website forms, messages) before enabling them.
3. **Stage 5** — OCR/PDF import, only after the owner decides about external services.
4. Wishlist: task calendar/kanban, configurable refusal reasons, snapshot retry.

Other ideas remain in `docs/WISHLIST.md`.
