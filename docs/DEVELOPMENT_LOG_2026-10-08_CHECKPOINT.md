# Development checkpoint — 2026-10-08

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Purpose

Control point after completion and manual verification of the client driver-license history slice. This log records the current project state and the agreed next development sequence so the project can be resumed without relying on chat history.

## Completed foundation

- Local-first Windows CRM architecture is established: FastAPI + SQLAlchemy + PostgreSQL + Alembic + Jinja2/vanilla JS/CSS.
- Client CRM supports client records, insurance/communication contacts, validation, duplicate phone lookup, relationships and passport data.
- Reusable vehicles and client-vehicle links are implemented.
- Operational tasks and dashboard are implemented, including annual recurrence and Request ↔ Task linkage.
- Insurance Request is a central case object separate from Client and Task.
- OSAGO request data, participants/roles, vehicle rules and request-specific driver snapshots are implemented.
- Driver-license history is now a separate reusable client entity with current/historical records and category-specific experience dates.
- VU create/edit/delete, validation highlighting and Russian date normalization were manually verified by the user.

## Persistence and documentation audit

The durable project record currently consists of:

- `docs/DEVELOPMENT_CONTEXT.md` — primary living source of truth for architecture, decisions, current domain state, important fixes and roadmap.
- `docs/DEVELOPMENT_LOG_2026-10-05*.md` — historical logs for the initial foundation, vehicles, tasks/dashboard and request work.
- `docs/DEVELOPMENT_LOG_2026-10-07_DASHBOARD_REQUEST_FIXES.md` — dashboard/request regression and recovery history.
- `docs/DEVELOPMENT_LOG_2026-10-07_REQUEST_TASK.md` — Request ↔ Task implementation history.
- `README.md` — user-facing current project status and local development instructions.
- Alembic migrations through `0019_driver_license_history.py` preserve the database evolution in source control.
- Regression tests cover client passport, contact validation, driver-license history, requests, task recurrence/request links, vehicle links/validation and UI regressions.

Important architectural decisions are therefore no longer dependent on the chat transcript alone.

## Documentation corrections made at this checkpoint

- Corrected the VU history journal: deletion is now documented as an explicit user-confirmed action rather than saying that no delete endpoint exists.
- Updated README dashboard wording to match the current bucket/counter behavior.
- Added current Requests and driver-history slices to README.
- Added a formal staged roadmap to `DEVELOPMENT_CONTEXT.md`.

## Current roadmap

### Stage 2 — reusable application data

First priority: make an insurance request complete enough to calculate without re-entering core data.

- reusable client addresses with history;
- reusable client document metadata/files;
- identity/document selection and request snapshots;
- request completeness/missing-data support where needed.

### Stage 3 — calculation and offers

Create the internal insurance calculation model before connecting external providers:

- calculation attempt;
- insurer/aggregator/provider;
- status/result/error metadata;
- quote/offer;
- multiple offers per request;
- selected/rejected offer and refusal reason;
- preserved calculation snapshot.

### Stage 4 — insurer/aggregator connectors

Introduce a provider-neutral connector boundary and implement one real end-to-end provider first. Keep authentication, mappings, retries, rate limits and provider-specific errors outside the core domain model.

### Stage 5 — policy/payment/renewal

Add issued policies, policy documents, payments, policy statuses/dates and renewal records linked to actual policy end dates.

### Stage 6 — automation

Add n8n/API workflows, inbound channel identification, automatic request enrichment and provider/payment events. Keep n8n optional.

### Stage 7 — productization

Add Settings, user-facing Exit, backup/restore, installer, bundled assets and the final Windows deployment path.

## Deliberately deferred

- Gantt view — tracked in GitHub issue #2.
- Heavy local AI and pgvector.
- Large visual redesign until the main insurance workflow is functional.
- Multi-user permissions.
- Installer polish before the core domain workflow is stable.

## Recommended immediate next vertical slice

Do **not** start with a real insurer API yet.

The next implementation should be the **reusable client address + document foundation**, narrowly scoped to the data actually required by OSAGO/policyholder/owner processing. Once that data can be selected on a Request and snapshotted into the Request, build the first calculation/quote model. Then the first insurer/aggregator connector can use that normalized model instead of becoming a collection of provider-specific fields.

## Verification checklist before the next slice

On Windows:

```powershell
git pull
alembic upgrade head
pytest -q
.\.venv\Scripts\python -m ruff check .
```

Then launch the CRM, press **CTRL+F5**, and manually verify the affected vertical slice.


## Approved next integration — DaData (2026-10-08)

The optional DaData integration is approved as part of Stage 2.

Scope:
- address autocomplete/suggestions;
- passport issuing-authority lookup by FMS subdivision code;
- no DaData car-brand integration because an existing car-brand service is already used.

Constraints:
- no API key means no loss of core CRM functionality;
- key stays in local/server-side configuration and is never exposed to browser JavaScript or committed;
- CRM browser calls the local API, which calls DaData through an adapter;
- use debounce/minimum query length/deduplication to control the shared suggestion quota;
- preserve useful structured address data from a selected suggestion for future request/calculation snapshots;
- manual entry remains available.

The first implementation should remain narrowly scoped to client address + passport enrichment. Settings UI for DaData can be added after the provider slice works.

## UX refinement — new-client address entry and save feedback — 2026-10-12

- Removed the requirement to save the client before opening the address editor.
- If the user saves an address while creating a client, the UI validates required client fields and insurance contacts, creates the client first, then saves the address without closing the card.
- Added a transient toast confirming the address was saved and explicitly clarifying that the bottom save button applies to the client's main fields.
- Updated template cache-busting for JavaScript and CSS.
- Local browser verification remains pending after pull.

## Implementation update — 2026-10-12

- Added migration 0020_client_addresses and the reusable address-history entity.
- Added API endpoints for address CRUD and DaData address/FMS-unit suggestions.
- Added local-only DaData configuration, a server-side provider adapter, client-card address editor, and passport issuer autocomplete.
- Manual address entry remains available without credentials or when the provider is unavailable.
- Added initial schema validation tests. Full local verification is still pending; run the standard Windows checklist before treating the slice as complete.


## Client name requirement and phone input UX — 2026-10-12

- Added client-card validation requiring at least one of first name or surname. Middle name remains optional; do not require surname-or-patronymic as a separate rule because it would reject common inbound cases where the person gives only a name.
- Moved the `+7` country code into a fixed UI prefix outside the phone input. Users enter only ten digits; the national number mask no longer inserts or positions the caret around an editable `+7` string.
- Updated phone validation wording and cache-busting versions. Browser/API regression verification remains pending.


## Follow-up UX bug fixes — 2026-10-12

- Replaced the stale new-client address message with a hint that addresses can be added before saving the client.
- Updated client form validation so missing both first name and surname highlights both inputs; entering either clears the visual error. Added the corresponding CSS.
- Confirmed the separate phone mask script already formats a national number without the country code; refreshed its cache key alongside the app.js and CSS assets so browsers load the current implementation.
- Windows browser tests and backend validation are still pending.


## Client deletion and vehicle association UX — 2026-10-12

- Fixed additional phone rows to display a separate `+7` prefix, including rows switched from email to phone.
- Added a delete-client button with explicit confirmation and a DELETE API endpoint that soft-archives the client rather than physically deleting historical records.
- Renamed «Связать с моей карточкой» to «Связать с этой карточкой» and clarified that this is a CRM association only; legal vehicle ownership remains a separate role on the insurance request.
- Local test suite and Windows UI verification are pending.


## Process decision: mandatory chat handoff at significant milestones — 2026-10-12

User-approved workflow rule:
- At each significant milestone, proactively tell the user that it is a good point to start a new chat.
- Before the handoff, update DEVELOPMENT_CONTEXT.md, this log, and roadmap/wishlist if priorities changed.
- Prepare a single copy-ready, self-contained message for the next chat with repository/branch, documentation to read, latest verified state, relevant commit, constraints, and next step.
- User copies the message into a new chat; do not wait until the context limit appears imminent.
- Avoid needless handoffs after trivial edits. Report test status only as actually verified.

Latest checkpoint: user confirmed pytest -q reports 130 passed in 1.82s, then confirmed Ruff passes after commit d7972dc fixed import ordering in src/auto_insurer/services/clients.py. Client form/address/phone UI fixes are reported working. Repository evg1394/auto-insurer, branch crm-foundation.


## Implementation checkpoint — reusable client document registry

A backend foundation was prepared on `feature/client-document-registry`:

- Added `client_documents` model with current/historical metadata.
- Added Alembic migration `0021_client_documents`, including a backfill of existing passport columns into a current passport document.
- Added client-scoped list/create/update endpoints. STS/PTS/ePTS records require a linked vehicle; the existing dedicated driver-license history remains unchanged.
- Current passport updates through the new document API synchronize the legacy passport columns for existing compatibility.
- Added schema/model tests and updated README/development context.

This checkpoint is **not yet locally verified**. Client-card UI, file bytes/storage, and request snapshots are not included in this backend slice. Next: run migration/tests/Ruff on Windows, correct any failures, then wire document history into the client card before implementing request snapshots.


## Client document registry UI implementation — 2026-10-14

Implemented on `feature/client-document-registry` after the user confirmed migration 0021, 134 tests and Ruff passed for the backend foundation.

- Added the client-card «Документы клиента» section and inline editor for reusable document metadata.
- Added document types for passport, STS, PTS, ePTS, insurance policy, mortgage document, credit agreement, EGRN extract and other.
- Added vehicle selector for vehicle documents, current/history status, editing existing records and issuer/series/number/dates/notes.
- Added CSS and cache-busting asset references.
- Kept passport compatibility: current registry passport populates the legacy form inputs; client create/update service synchronizes legacy passport fields back into the current registry record.
- Added UI regression tests in `tests/test_client_document_ui.py`.
- No binary document upload is implemented. Request document selection and snapshots remain pending.
- New UI and passport synchronization code have **not yet been verified by the user on Windows**. Do not claim tests passed for these latest changes.
- Next verification commands from PowerShell: `git pull`, `..venv\Scripts\python -m alembic upgrade head`, `..venv\Scripts\python -m pytest -q`, `..venv\Scripts\python -m ruff check .`, then CTRL+F5 and manually test the document editor.
- Preserve the user's existing local change in `tests/test_ui_regressions.py`.


## Passport history removed by user decision — 2026-10-14

The user explicitly rejected passport history as unnecessary and requested a compact client-card experience. Current passport data remains on the client row. New clients see editable passport fields; existing clients see a read-only summary and «Изменить» button. Passport is removed from the reusable document registry, passport sync between Client and ClientDocument is removed, and migration 0022 deletes redundant passport registry rows while preserving current passport columns. Historical driver-license behavior remains as-is. History for STS/PTS/ePTS was not newly agreed as a product requirement; do not expand it without discussion.


## 2026-10-19 — Request snapshot foundation

- Began Stage 2 on `feature/request-data-snapshots`, based on the locally verified client-document registry feature.
- Added migration `0023_request_data_snapshots`, immutable versioned `RequestDataSnapshot` records, and API endpoints to create/list snapshots for a request.
- Snapshot payload currently captures primary client identity/passport, active contacts, address history, driver-license history/categories, supporting document metadata, active request participants and linked vehicle details alongside request/product data.
- Added initial regression tests. No claim of local test success yet; Windows/PostgreSQL migration, pytest, Ruff, and browser verification remain pending.
- Next slice: connect snapshot creation to the request save flow only after participants and insured objects have been saved, then verify that later client/vehicle edits do not mutate older snapshots.


## 2026-10-19 — Request snapshots: local and API verification

- User confirmed the local Windows/PostgreSQL workflow is green: Alembic migration applied, `pytest -q` passed, and `ruff check .` passed after the import-only lint correction. The user also launched the application successfully.
- Swagger manual test passed: create snapshot via `POST /api/requests/{request_id}/snapshots`, then retrieve ordered versions with `GET /api/requests/{request_id}/snapshots`. Versions 1 and 2 persisted as separate records.
- After version 2 was created, the client address was updated. `GET /api/clients/{client_id}/addresses` confirmed the current address was updated at 10:52, while both snapshots still contained the previous address from before 10:52. This verifies that later client-address edits do not mutate existing snapshot JSON.
- Request form code calls snapshot creation after saving participants and the linked vehicle; this is present in source, but a browser-driven create/edit test has not yet been reported. Next: manually save a request through the UI, verify a snapshot version is added, edit/save again, and confirm a new version is added while the earlier one remains unchanged.
- PR #4 remains a draft and unmerged, based on PR #3's feature branch. Do not merge either PR without explicit user consent.


## 2026-10-19 — Request snapshot UI verification complete

- User verified through the browser that saving the request created snapshot versions 3 and 4.
- Versions 1 and 2 retained their earlier data, confirming that the UI save flow appends snapshots rather than overwriting prior versions.
- Request snapshot milestone is manually verified across API, client-address edits, and browser request save/edit flows. The PR remains a draft and is not merged.
- Important scope note: append-only behavior is enforced by application design; the schema has a unique `(request_id, version)` constraint but does not prevent a privileged direct SQL update. Do not claim database-level immutability.
- Recommended next slice from Stage 2: select applicable client/vehicle document metadata for an insurance request and capture the selected document references/data in the request snapshot. Keep binary file upload/storage separate until its storage and lifecycle are designed.


## Implementation milestone — request document selection (2026-10-19)

- Started a separate stacked branch, `feature/request-document-selection`, from `feature/request-data-snapshots`. Draft PRs #3 and #4 remain open and unmerged.
- Added `request_document_selections`, a request-scoped relation to reusable client document metadata. Duplicate selections are prevented by a unique constraint; selected documents are protected from deletion while referenced by a request.
- Added request-document API endpoints to list applicable document metadata and replace a request's selected document set. The service restricts choices to documents belonging to the request client/active participants and, for vehicle-specific documents, the vehicle linked to the request.
- Added a document picker to the request form. It lists client documents and documents for the selected vehicle, remembers selection while the form is open, and allows saving with no documents.
- New snapshots now include a top-level `selected_documents` list and expose only selected documents in each client payload. Existing snapshot JSON is not rewritten.
- Binary file storage remains explicitly out of scope.
- Automated tests and documentation were updated. Runtime verification against the local Windows/PostgreSQL environment and browser testing still need to be run after pulling the branch.


## 2026-10-19 — Request document selection regression hardening

- Fixed a data-loss edge case: if the request document list failed to load (or was still loading), the form could otherwise submit an empty checkbox list and clear a previously saved selection.
- Added a retry action and a save guard while document options are loading or failed; a regression assertion was added to `tests/test_request_snapshots.py`.
- JavaScript syntax check passed. Python tests, Ruff, Alembic migration, and browser verification remain pending because the local Windows/PostgreSQL environment is not available through this session.
