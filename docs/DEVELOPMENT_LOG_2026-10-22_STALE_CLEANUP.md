# Automatic stale calculation cleanup ? 2026-10-22

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Implemented

- Added migration `0027_stale_calc_marker` and persisted `requests.needs_fresh_calculation`.
- Added idempotent cleanup service and an hourly FastAPI background loop that runs immediately on startup and retries after failures.
- Future-start policy records preserve quote/calculation history. Once the effective start date arrives, attempts created on/before that effective date are removed.
- Without an issued policy, an elapsed request start date triggers cleanup and a persisted warning marker. A fresh calculation clears that marker, and calculations created after the cutoff are retained on later cleanup runs.
- Request UI shows a warning to create a fresh calculation when the marker is set.

## Verification

- `pytest -q`: 172 passed after cleanup.
- Ruff reported import ordering and timezone-style issues, being corrected before commit.
- JavaScript syntax check passed.
- DB migration and browser verification remain pending. Offline Alembic SQL generation currently fails in pre-existing migration `0021_client_documents` because it expects a live result set.


## Post-merge verification update

- PR #18 merged into `crm-foundation`.
- Local database migration succeeded: current revision is `0027_stale_calc_marker`; migrations `0026_issued_policies` and `0027_stale_calc_marker` both applied successfully.
- Post-migration tests: 172 passed. Ruff and JavaScript syntax checks passed.
- Four deprecation warnings identify the `FastAPI.on_event` lifecycle hooks; functionality works, but migration to a lifespan context manager is recommended.
- Manual browser verification remains pending.
