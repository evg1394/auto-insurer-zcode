# Start here — hand-off for a new session

Read this file, then the four documents it names. Everything below is already decided; do not re-ask the owner
about it.

## What this project is

AutoInsurer CRM — a local CRM for an insurance agent (Windows, one user, all data on this PC). The owner is not
a programmer and judges results, not code. Product and process rules live in `docs/AGENT_HANDOFF.md`; section 11
there is the definition of done for every step.

## Where we work

- Folder: `D:\AutoInsurer\fork-auto-insurer` (a separate copy with its own `.venv` and `.env`; the owner's
  original working copy is `D:\AutoInsurer\auto-insurer` — do not touch it).
- GitHub: `evg1394/auto-insurer-fork`, branch `fork-main`.
- The fork is an **independent project**: never merge the original repository into it and never push to
  `evg1394/auto-insurer`. See `docs/FORK_NOTES.md`.
- One task = branch `feature/<task>` → local checks → merge into `fork-main` → push → watch GitHub Actions →
  write a step in `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md` → report to the owner in Russian.

## State on 2026-11-18

- Database revision `0034_request_task_title`; `start-crm.cmd` applies migrations on every start.
- 541 tests pass locally with `$env:PYTHONUTF8='1'`, one environment-only failure (see `docs/FORK_NOTES.md`),
  Ruff and `node --check` clean, CI green.
- Recently added (development log steps 32–57): backup and restore, the «Выход» button, the client card's
  policies/history blocks, search across clients/requests/policies (Ctrl+K), client cards with numbers,
  `/analytics`, commission (КВ), scans of client documents, the real «Полисы» and «Документы» pages with
  filters/links/scan downloads, the themes «Тихий люкс» and «Обсидиан и шампань», a real «Задачи» page, and
  automatic request tasks with one-click «Взять в работу / Отменить».

## What to read first

1. `docs/FORK_NOTES.md` — rules, current state, known debt, the next tasks in the owner's order.
2. `docs/AGENT_HANDOFF.md` — product rules and the definition of done.
3. `README.md` — what the product can do now.
4. The last three steps of `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`.

## Next task

The owner approved the redesign plan in `docs/REDESIGN_PLAN.md`. Stages 2–3 are in place (Customer 360°, policy drawer, 60/30/14 renewals). **Stage 4 — agent notes and
message templates** is next, plus per-block editing in the 360° card. Do not start Stage 5 (OCR) without the
owner's decision about external services.

## How to work and verify

```powershell
cd D:\AutoInsurer\fork-auto-insurer
$env:PYTHONUTF8='1'
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js) { node --check $f.FullName }
```

For UI work, keep the owner's data untouched: create a throw-away PostgreSQL schema (`check_<step>`), apply
migrations and seed demo rows there, then start the app with that schema only:

```powershell
# once, in psql as the app user: create schema check_45;
# Alembic gets the URL through configparser, so the percent sign must be doubled there:
$env:AUTO_INSURER_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/auto_insurer?options=-csearch_path%%3Dcheck_45'
.\.venv\Scripts\python -m alembic upgrade head
# The app reads the URL directly, so here it is a normal %3D:
$env:AUTO_INSURER_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/auto_insurer?options=-csearch_path%3Dcheck_45'
.\.venv\Scripts\python -m uvicorn auto_insurer.api:app --port 8899
```

Then take Chromium screenshots at 1280 and 390 px in every theme, check there is no horizontal page scroll,
and report in simple Russian: what became possible, what was checked and how, the exact commands for the
owner's PC, what is needed from him. Drop the schema afterwards.
