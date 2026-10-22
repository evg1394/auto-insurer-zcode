# Automatic stale calculation cleanup ? 2026-10-22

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
