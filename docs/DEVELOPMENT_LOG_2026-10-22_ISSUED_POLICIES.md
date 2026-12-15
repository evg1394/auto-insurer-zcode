# Issued policy foundation ? 2026-10-22

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Scope

- Added `issued_policies` via migration `0026_issued_policies`.
- Added model/schema/service and `GET`/`POST /api/requests/{request_id}/policies`.
- Validates request/client alignment, that the vehicle is linked to the client, and that an optional quote belongs to the same request.
- Captures insurer/product, policy number, premium/currency, issue date, effective dates, status, payment status and notes. Client reference is retained; request, vehicle and quote references can become null without destroying the issued-policy record.
- Recording an issued/active policy is the explicit issuance event; quote selection alone never issues a policy.

## Verification

- `pytest -q`: 168 passed.
- `ruff check .`: passed.
- `git diff --check`: passed.
- Migration execution and browser/UI verification remain pending. Tests were run with `PYTHONPATH` pointing to this worktree because the available virtual environment is editable-installed against the original project directory.

## Next

Build the policy list/create UI on the request card, then add automatic stale calculation/quote cleanup driven by the policy effective start date.
