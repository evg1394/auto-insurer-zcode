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

GitHub Actions cannot run here yet: the repository is pushed with a token that has no `workflow` scope, and
GitHub rejects any push that creates or updates `.github/workflows/ci.yml`. That is why the workflow file is
not in this repository; the same checks run locally before every merge:

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js, extension\*.js, extension\adapters\*.js) { node --check $f.FullName }
git diff --check
```

Two tests fail on this PC for environment reasons only and are not a regression:
`tests/e2e/test_extension_flow.py::test_extension_fills_page_and_delivers_offers` (port 8765 is used by the
running app) and `tests/test_request_status_history.py::test_migration_chain_renders_offline_sql` (Windows
console encoding in the child process). On Linux both pass.

To bring GitHub Actions back: grant the GitHub CLI token the `workflow` scope once
(`gh auth refresh -s workflow`) and restore the workflow file.

## Running it for a look

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m uvicorn auto_insurer.api:app --port 8898
```

Then open http://127.0.0.1:8898. It uses the same local PostgreSQL as the main copy (same `.env`), so data is
shared, but the second instance does not disturb the first one on port 8765.
