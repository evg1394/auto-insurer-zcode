# Development log — 2026-10-05

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Client contact validation / phone mask

### Observed bug

The first client-card implementation had a faulty phone formatter. A new phone field initially became `+7 (7`, each typed digit introduced another `7`, and deletion did not work as expected.

### Fix

Added `src/auto_insurer/web/static/phone-mask-fix.js` and loaded it after `app.js`.

The compatibility layer now:

- keeps `+7` as a fixed prefix;
- treats only the following 10 digits as user input;
- formats the number as `+7 (XXX) XXX-XX-XX`;
- supports deletion back to `+7 ` without reintroducing the country-code digit;
- normalizes pasted `7XXXXXXXXXX` / `8XXXXXXXXXX` values correctly;
- preserves the approximate caret position while formatting;
- replaces the global `phoneDigits`, `formatPhone` and `normalizePhone` functions used by the current `app.js`, so live duplicate lookup receives the correct local digits;
- repairs the initially rendered phone field as well as dynamically created phone fields.

The script passes `node --check` syntax validation and the formatter logic was manually exercised against empty, partial, formatted, and pasted phone values.

### Existing validation status

The Python test suite remains green: 13 tests passed for contact validation.

### User verification

The user verified the repaired mask manually. New client creation, `+7 ` prefix behavior, digit entry, deletion, duplicate lookup, and persistence now work correctly.

## Related clients / family links

### Decision

Family members remain separate `Client` records. A relationship is an optional link between two client records; it is not a new family entity.

### Implementation

Added migration `0004_client_relationships` and the `ClientRelationship` model. The relationship currently supports two intentionally generic types:

- `family` — семья;
- `related` — связанный клиент.

The link is symmetric: the same relationship is visible from either client card. The service canonicalizes the two UUIDs before storing the link, prevents self-links, and avoids duplicate links of the same type. Deleting from either side removes the same relationship.

Added API endpoints:

- `GET /api/clients/{client_id}/relationships`
- `POST /api/clients/{client_id}/relationships`
- `DELETE /api/clients/{client_id}/relationships/{relationship_id}`

The client card now has a **Связанные клиенты** section. It appears as an informational block for a new unsaved client; after saving an existing client, it allows searching existing clients, selecting `Семья` or `Связанный клиент`, adding the link, viewing current links, and removing them.

This is deliberately generic for now. More specific semantic relations such as spouse/parent/child should be introduced only when the insurance domain needs them, rather than overcomplicating the client foundation prematurely.

### Important compatibility note

When updating the web template during this slice, the previously fixed `phone-mask-fix.js` loader was restored explicitly after `app.js`. This compatibility layer must remain loaded until the phone formatter is refactored cleanly into the main JS module.
