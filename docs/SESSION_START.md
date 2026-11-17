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

## State on 2026-11-17

- Database revision `0033_policy_commission`; `start-crm.cmd` applies migrations on every start.
- 443 tests pass locally, one environment-only failure (see `docs/FORK_NOTES.md`), Ruff and `node --check`
  clean, CI green.
- Recently added (development log steps 32–42): backup and restore, the «Выход» button, the client card's
  policies/history blocks, search across clients/requests/policies (Ctrl+K), client cards with numbers,
  `/analytics`, commission (КВ), scans of client documents.

## What to read first

1. `docs/FORK_NOTES.md` — rules, current state, known debt, the next tasks in the owner's order.
2. `docs/AGENT_HANDOFF.md` — product rules and the definition of done.
3. `README.md` — what the product can do now.
4. The last three steps of `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`.

## Next task

Tabs **«Полисы»** and **«Документы»**: replace the placeholder sidebar links (`#policies`, `#documents`) with
real pages — lists with filters, links into the client card/request, the scan where one exists. After that the
owner asked for two more themes: «Тихий люкс» (light, warm alabaster and ink) and «Обсидиан и шампань» (dark
obsidian with champagne gold); the palettes are written down in `docs/FORK_NOTES.md`.

## How to work and verify

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js) { node --check $f.FullName }
```

For UI work, start the app on a test schema (see the end of `docs/AGENT_HANDOFF.md`), take Chromium screenshots
at 1280 and 390 px in both themes, check there is no horizontal page scroll, then report in simple Russian:
what became possible, what was checked and how, the exact commands for the owner's PC, what is needed from him.
