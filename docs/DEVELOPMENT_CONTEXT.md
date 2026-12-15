# Auto Insurer CRM — Development Context

> **Исторический журнал.** Основная часть этого файла описывает ранний этап до перехода на веб-интерфейс
> (PySide6, ветка `crm-foundation`, другой путь). Актуальное состояние — `README.md`, `docs/SESSION_START.md`,
> `docs/FORK_NOTES.md` и Wiki. С 0.2.0 проект работает только на SQLite (PostgreSQL удалён), лицензия — MIT.
> Не использовать этот файл как инструкцию по запуску.

> Living development journal for continuity between development sessions. Update this file after meaningful architectural decisions, completed milestones, important bugs/fixes, and before/after major refactors. Do **not** store passwords, tokens, `.env` contents, personal client data, or other secrets here.

## Project

- Name: Auto Insurer CRM
- Repository: `evg1394/auto-insurer`
- Current development branch: `crm-foundation` (work goes through short-lived feature branches and PRs). **The current state, process and next steps are in `docs/AGENT_HANDOFF.md`; the step-by-step log is `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`.** The remainder of this file is the older journal and may mention superseded branches.
- Target platform: Windows desktop, local-first, one user per installation.
- Project directory used during development: `D:\AutoInsurer\auto-insurer`
- Goal: a self-hosted/local CRM for an insurance agent, eventually distributed as a normal Windows installer that installs/checks required components and leaves the user with a ready-to-run application.

## Product goals

The CRM should reduce repetitive manual work in the insurance-agent workflow:

1. New request arrives through Telegram, MAX, or less often WhatsApp.
2. Receive client data/documents: scans, photos, PDFs, text.
3. Reuse extracted/stored data when calculating insurance on multiple insurer/aggregator sites.
4. Record calculations, selected offers, refusals, payments, policies, and follow-up tasks.
5. Handle renewals/prolongations and reminders.
6. Keep contacts and tasks as first-class CRM functionality; deals are useful but secondary.
7. Provide a local API so n8n can automate workflows without making the CRM dependent on n8n.
8. Optional AI/chat agent can be added later; it must not be required for core CRM operation.

## User workflow currently understood

- Channels: Telegram, MAX, occasionally WhatsApp.
- Main insurance products: OSAGO, KASKO, mortgage insurance; less often personal accident, travel, property, DMS and similar products.
- Documents can include passport, STS, PTS/ePTS, driver's licence, old policy, mortgage debt/bank-app evidence, credit agreement, EGRN and other requested documents.
- About 5 insurer personal accounts and about 5 agent aggregators are initially sufficient targets; more can be added later.
- The agent chooses the offer and may present several options to the client.
- After a positive decision, the agent usually opens the saved quote/project and manually clicks to issue/buy.
- Payment confirmation can arrive from an insurer or from the client; some insurers send payment notifications.
- Policy delivery can be automatic to the client's email or manually downloaded/printed/sent by the agent.
- Renewals are currently tracked partly through insurer/aggregator calendars.
- Current CRM is WireCRM; contacts and tasks are the most useful parts, while deals are used only partially because too much is manual.
- Current major pain points: entering the same data repeatedly on multiple insurer/aggregator sites; manually checking renewal policies; manually creating contacts/deals/tasks and follow-up tasks.

## Client/domain decisions

- Family is **not** a single client entity. Family members remain separate clients and may have a relationship/link such as "family" or related accounts.
- Ownership, policyholder/insured, and driver are distinct roles. An owner does not have to be the policyholder or a driver.
- A policy/application may have multiple participants.
  - OSAGO/KASKO: multiple drivers.
  - Mortgage: potentially multiple co-borrowers.
  - Travel/accident: potentially multiple insured persons.
  - IFL: usually one person.
  - DMS: usually one person.
- Historical document/data values matter where operationally useful. Previous driver's licence details are retained after replacement; passport history is intentionally not retained because only the current passport is needed.
- One application instance = one user; no roles/multi-user permissions are required initially.

### Client contacts — decided model

Separate **insurance contact data** from **communication channels**. Insurers require the client's mobile phone and personal email; messengers are relevant to the agent but are not insurance contact requirements.

- A client may have multiple phone numbers and multiple email addresses; do not limit the model to one of each.
- Each contact should carry its type, value, primary/preferred status, and optionally a comment/archive state.
- A contact should also have a semantic purpose/category so the CRM can distinguish data used for insurance from communication channels.
- Initial semantic categories:
  - `insurance`: contacts that can be selected/provided for insurance оформлении (especially mobile phone and personal email).
  - `communication`: channels used by the agent for communication.
- Contact types should include at least:
  - phone
  - email
  - Telegram
  - MAX
  - WhatsApp
  - extensible "other" if needed.
- For physical-person insurance workflow, the CRM should treat a mobile phone and a personal email as required/expected insurance contacts, but this requirement should **not** be encoded as a universal property of `ClientContact`, because requirements may differ by client type and insurance product.
- The UI should make the distinction obvious, e.g. separate blocks for **Insurance contacts**, **Additional contacts**, and **Messaging / communication channels**.
- When an insurance application is created, it should reference/select the exact phone/email to use rather than assuming the first contact is correct.
- This model should support future n8n workflows such as incoming Telegram message -> identify client by messaging channel -> retrieve the client's selected insurance contacts.

### Client contact validation — current UX rules

The first client-card verification produced three concrete requirements, now implemented in the web UI and API:

1. **Phone mask:** insurance phone numbers are Russian mobile numbers and must be entered as `+7 (___) ___-__-__`. The `+7` prefix is inserted automatically; the user enters only 10 digits. The API stores the canonical form `+7XXXXXXXXXX`.
2. **Live duplicate detection:** while entering an insurance phone, after at least 4 digits the browser checks the local API with a short debounce and displays matching clients. With all 10 digits entered, the result represents matches for the full number. When editing a client, that same client's own phone is excluded from the duplicate list.
3. **Email validation:** insurance email must use Latin characters, contain one `@`, have at least one domain character before a dot and at least two characters after the final dot, and never contain `..`. The same rule is enforced client-side and server-side.

The duplicate lookup is exposed as `GET /api/clients/phone-matches`. The service normalizes stored phone formatting at query time so existing values such as `+7 900 ...` can still be found. The implementation intentionally does not make the phone globally unique: the CRM should warn about existing matches, not prevent legitimate shared numbers (for example family members).

### OSAGO request form refinements — 2026-10-06
- Vehicle now has a dedicated `is_foreign_registered` flag for the transport's registration state. It is explicitly separate from the existing PSM / special-document flag.
- OSAGO request registration country is derived from the selected vehicle: foreign-registered vehicle → other countries; otherwise Russia. Person `is_nonresident` remains independent.
- OSAGO trailer UI is available only for category C and is reset/disabled for other categories.
- Unlimited driver admission hides the complete driver section and excludes driver participants from the saved request.
- Current and previous driver licence foreign-status fields show country only when the corresponding foreign checkbox is enabled.

- Request UI is organized into: **Request parameters** (insurance type, source, title), **Main data** (policyholder, owner, vehicle, usage purpose, trailer, driver admission/drivers), and **OSAGO parameters** (insurance dates, vehicle registration country, registration/inspection mode, usage period, request-level insurance phone/email).
- Vehicle registration country is a **transport attribute of the OSAGO request**, not a person/residency attribute. Client `is_nonresident` is independent and must not drive vehicle registration logic.
- Russia registration periods: 3–9 months and 10+ months. When "For registration / technical inspection" is enabled, the only period is "up to 20 days"; the UI derives the end date as start date + 19 days.
- Other-country registration periods: 5–15 days, 16 days to a month, 2 months, then exact 3–12 months.
- Trailer is available only for vehicle category C in the OSAGO request UI and service validation.
- Limited driver admission shows driver records; unlimited admission hides the driver list and does not persist driver participants.
- Driver licences support Russian and foreign variants. Foreign current/previous licences make series optional (max 4 chars), allow a number up to 10 characters after whitespace is ignored for validation, and require country of issuance. Foreign formatting itself is preserved in stored values.
- Previous licence data is optional. When enabled it stores previous series/number, foreign/domestic variant, and previous full name. Issue date and category-specific experience belong only to the current licence. A "name unchanged" flag can auto-copy the client's current name in the UI.
- Insurance phone/email are copied from the selected policyholder's insurance contacts into the request and remain editable only for that request.
- Passport data is stored directly on the client record with only the current values; the client card shows a compact summary for existing clients and an explicit edit action. Passport history is not retained. Addresses remain reusable historical client data. Passport/address snapshots into requests are still planned before provider automation is built.
- Client is_nonresident is stored on the client card as a person-level flag. Foreign passport/identity document handling belongs to the client document model, not to vehicle or OSAGO registration logic.

## Request/task lifecycle decision — 2026-10-06

- A **request is a central insurance case**, not an actionable task. It stores the insurance need, selected insured object(s), participants/roles, product parameters, current lifecycle status, and later calculation attempts, quotes, policy and history links.
- Creating a request must **not automatically create a generic task**. The request status itself is enough to represent the normal progression through data collection, calculation, offer, decision and issuance.
- Tasks should be created when a concrete agent action is needed, for example: collect missing documents/data, follow up with a client after an offer, confirm payment, or perform renewal preparation.
- A future task model should support an explicit **Request ↔ Task** relation. The current MVP task schema still stores only a client relation, so this part is architecturally intended but not yet physically implemented.
- The eventual automated flow is therefore: inbound message/manual entry → request created → request moves through lifecycle → tasks are generated only for actionable follow-ups → quote/policy/renewal records are attached as the workflow advances.
- Request deletion is currently a hard delete for the MVP because calculation/quote/policy history tables are not implemented yet. When dependent historical entities exist, destructive deletion should be replaced or guarded by archive/cancel semantics.

## Architecture decisions

- PostgreSQL is the primary database, not SQLite.
- Current database: PostgreSQL 18.x.
- SQLAlchemy 2.x for ORM/data access.
- Alembic for schema migrations.
- **UI direction changed from PySide6 to a local web UI.** PySide6 is no longer the planned user-facing interface.
- The web UI is served by the same local FastAPI application that provides the API.
- Initial frontend stack: server-rendered Jinja2 templates + CSS + small vanilla JavaScript. Avoid React/Vue/npm complexity until there is a concrete need for a heavier client-side application.
- FastAPI provides the HTML routes and static assets as well as JSON API endpoints. FastAPI officially supports both Jinja2 templates and static frontend files.
- The UI should remain usable offline/local and should not depend on external CDNs for core operation; frontend assets should eventually be bundled with the application.
- A desktop wrapper/browser launch can be added later without changing the frontend itself.
- FastAPI/Uvicorn is the local application/API layer.
- psycopg 3 for PostgreSQL connectivity.
- API is an architectural boundary for integrations such as n8n. Business operations should go through the application/service/API layer rather than n8n writing directly into PostgreSQL.
- Documents should ultimately be handled as files plus metadata/checksums (e.g. SHA-256), rather than putting arbitrary document binaries directly into ordinary business tables.
- An event/audit trail is desirable as a future bridge for automation, n8n and AI-agent features.
- pgvector/semantic search is optional future functionality, not a current dependency.
- n8n is optional. Core CRM must work fully without n8n.
- Local AI is not a current target: development machine has 16 GB RAM and 2 GB GPU, so heavy local LLM/document processing is intentionally deferred.
- Docker is intentionally avoided for the local deployment path; the desired end product is a simple Windows installer.

## Installer vision

Eventually provide a single Windows installer, e.g. `Auto Insurer CRM Setup.exe`, which:

1. Checks Windows/environment prerequisites.
2. Checks for a compatible PostgreSQL installation and avoids blindly reusing unrelated PostgreSQL instances.
3. Installs/configures PostgreSQL if needed.
4. Creates the application database and DB user as required.
5. Applies Alembic migrations.
6. Installs the application and bundled web frontend.
7. Creates a shortcut that starts the local application and opens the CRM in the default browser, or later launches a desktop wrapper around the same web UI.
8. Can later include optional n8n setup rather than making n8n mandatory.

Python is required during development. For the final end-user installer, investigate packaging the application so the user does not need to manually install Python; PostgreSQL remains a separate system service/component unless a better packaging approach is chosen.

## Current development environment

- Windows.
- Python: 3.14.8.
- Python requirement in `pyproject.toml`: `>=3.14,<3.15`.
- Ruff target: `py314`.
- Git installed and working.
- PostgreSQL 18.6 installed and running as Windows service `postgresql-x64-18`.
- Existing unrelated PostgreSQL service `PostgreSQL_For_Odoo` also exists; do not confuse it with the CRM database.
- CRM database: `auto_insurer`.
- CRM DB user: `auto_insurer_app`.
- Local `.venv` exists at `D:\AutoInsurer\auto-insurer\.venv`.
- `.env` is local-only and must never be committed.
- `.env.example` is tracked and documents configuration without secrets.

## Installed Python stack verified during development

The first successful install on Python 3.14.8 included current compatible releases of:

- PySide6 6.11.2 (legacy UI dependency retained temporarily during migration; remove once web UI is confirmed)
- psycopg 3.3.6 / psycopg-binary 3.3.6
- SQLAlchemy 2.1.3
- Alembic 1.20.0
- FastAPI 0.142.2
- Uvicorn 0.54.0
- Pydantic 2.13.5 / pydantic-settings 2.15.0
- pytest 8.4.2
- Ruff 0.16.10
- Jinja2 added for the web UI.

Exact versions are environment observations, not necessarily intended long-term pins.

## Important fixes already made

### Python version mismatch

Initial project configuration required Python `>=3.12,<3.14`, while the current stable target chosen for the project became Python 3.14.8. `pyproject.toml` was updated to `>=3.14,<3.15` and Ruff target `py314`. The local checkout had to be updated with `git pull` before installing dependencies.

### Database credentials/configuration

The first application launch tried to connect as `auto_insurer`, while the actual application role is `auto_insurer_app`. The tracked `.env.example` was corrected. The real `.env` is local and contains the actual password.

### Empty database schema

After the database connection was corrected, the application reached PostgreSQL successfully but reported that relation/table `clients` did not exist. Running `alembic upgrade head` created the schema. The CRM then launched successfully and displayed the clients list.

### UI architecture decision

The initial PySide6 UI was intentionally minimal and became the wrong long-term choice for a CRM with many forms, tables, documents, tasks, integrations and a future AI chat. The project therefore switched to a local web UI while keeping FastAPI, SQLAlchemy and PostgreSQL unchanged.

The first web slice now includes:

- FastAPI-served Jinja2 HTML page;
- bundled CSS and vanilla JS;
- local sidebar/navigation shell;
- client list with search;
- new-client modal;
- multiple insurance phone/email contact rows;
- Telegram/MAX/WhatsApp communication channels;
- browser-side validation for required mobile phone + personal email;
- creation through the existing `/api/clients` endpoint.

The `auto-insurer` entry point now starts Uvicorn and opens the local CRM URL in the default browser.

### First visual verification of web UI

The user successfully launched the web UI and provided a screenshot showing the current CRM shell: dark left sidebar with Clients/Tasks/Policies/Documents navigation, main Clients page, search field, Refresh button, New Client button, and an empty client table. The visual direction was accepted as a good foundation; detailed visual polishing is intentionally deferred until the information architecture and client workflows are functional.

A circular element visible at the bottom-right of the screenshot belongs to the user's FluxDown browser extension and is **not** part of the CRM UI; it should not be removed or treated as a CRM bug.

### First client-card vertical slice implemented

The first client-card implementation has been committed on `crm-foundation`. It adds:

- `ClientUpdate` schema;
- `PUT /api/clients/{client_id}` endpoint;
- service-layer client update with contact replacement;
- saving of the previously modeled `gender` field during create/update;
- double-click on a client row to open its card;
- create/edit reuse of the same client form;
- multiple insurance phone/email rows;
- primary/preferred contact checkbox;
- Telegram/MAX/WhatsApp communication fields;
- validation for required insurance phone + email;
- save-and-refresh workflow.

The user then verified the slice on Windows: creation, editing, saving and persistence all work against the local PostgreSQL database.

### Contact validation refinement implemented

Following hands-on verification, the client contact UX/API was refined:

- phone input now has an automatic `+7 (___) ___-__-__` mask and canonical `+7XXXXXXXXXX` storage;
- live duplicate lookup was added to the phone field with debounce and an inline match list;
- duplicate lookup excludes the client currently being edited;
- email gets a stricter Latin-only structural validation and immediate field feedback;
- Pydantic validation now enforces the same phone/email rules server-side, so browser validation is not the only protection;
- `GET /api/clients/phone-matches` was added as a dedicated local lookup endpoint.

No database migration is required for this refinement because it changes validation and lookup behavior only; existing contact rows remain compatible.

### Task actions and future Gantt

Task detail now supports «Редактировать», «Удалить» and «Завершить». Editing uses the existing TaskUpdate API and preserves task status/recurrence years; changing dates is recognized by the service as a manual schedule change. Deletion is exposed as `DELETE /api/tasks/{task_id}` and affects only the selected task.

A Gantt planning view is explicitly deferred and tracked as GitHub issue #2. The intended Gantt is an additional planning view, not a replacement for the operational dashboard/list, and should become a higher-value slice once tasks can be grouped and linked with dependencies or milestones.

## Current working state / checkpoint

Before the web UI migration, the CRM launched as a PySide6 desktop application and connected successfully to PostgreSQL. That working checkpoint was committed to `crm-foundation` with:

`897adfdecaf28f7a9782be5a9c08b198e8d9d102`

Commit message: `chore: checkpoint working CRM with PostgreSQL`

The web migration is currently implemented on top of that foundation and has been visually verified by the user. The first client-card vertical slice is implemented and verified. PySide6 remains in dependencies temporarily and should be removed after the web UI is fully verified.

## Development approach

Use vertical slices rather than building the entire architecture upfront. The current first web slice is:

`Browser -> FastAPI/Jinja2 -> service/application layer -> SQLAlchemy -> PostgreSQL`

The JSON API remains available for n8n and future external integrations.

Every meaningful slice should remain runnable. Before major refactors, create a Git checkpoint. Keep migrations and code in Git; local DB data and secrets are never treated as source control artifacts.

## Next planned slice: Client card / identity data

The first client-card slice is now working. Before moving to vehicles/policies, continue improving the client foundation where it has direct operational value:

- related clients / family links;
- historical documents/data and reusable identity information;
- clearer contact selection/primary-contact behavior if real use exposes issues;
- then move to the next domain entity rather than overloading the client card with policy-specific roles.

Desired behavior:

`Client list -> New client / open client -> card -> edit -> save -> return to list`

Do not prematurely overload the client entity with policy-specific roles. Those belong to application/policy participants and relationships.

## Future domain areas

Likely major entities/areas, to be designed incrementally:

- Clients
- Client relationships/family links
- Contacts and communication channels
- Documents and document metadata
- Vehicles and vehicle history
- Properties/real-estate objects
- Insurance applications/requests
- Application participants and roles
- Quotes/calculations
- Policies
- Tasks/reminders
- Renewals
- Payments/payment confirmations
- Insurer/aggregator integrations
- Events/audit history
- Local API/integration layer
- n8n connector
- Optional AI/chat agent
- Backup/restore

## Development journal policy

This file is a durable summary, not a transcript. Update it when one of the following happens:

- a major architecture/domain decision is made;
- a bug reveals an important implementation constraint;
- a setup/deployment issue is solved;
- a vertical slice is completed;
- a significant refactor changes project structure;
- before ending a substantial development session;
- approximately every 10–20 meaningful development messages if the session is long and the state has materially changed.

Keep entries concise and factual. Prefer "decision + reason + current state" over conversation history. Never put secrets or real client data here.


### Client action UX and dropdown removal

Manual verification exposed a fundamental usability problem with the row action dropdown: attempts to position the popover introduced page/scroll-container overflow, causing horizontal and vertical scrollbars and moving the menu off-screen. Rather than continue fighting table/overflow CSS, the product decision is to remove the dropdown entirely.

The client table action cell now uses a fixed **2 x 3 grid of six compact buttons**: Открыть, Задача, Заявка, Полисы, История, Документы. The first two are active; future-module buttons are visibly disabled until their domains exist. There is no Задачи (N) action-menu item anymore.

The Задач: N badge next to the client name is now an active button. Clicking it opens the dedicated client-tasks dialog directly, rather than opening the client edit card. This matches the meaning of the badge and avoids a hidden path through the edit form.

This also removes the action-popover CSS/positioning dependency from the client list, eliminating the source of the extra scrollbars.
### Client tasks dialog UX

The client-task dialog uses the top-right × as its only dialog-level close control. Task-level «Закрыть» buttons remain attached to individual tasks. Do not add a redundant bottom «Закрыть» dialog button.


### Task detail dialog and terminology

When task details are opened from the client-task list, hide the list dialog and restore it when the detail dialog is closed; do not stack two peer dialogs where the underlying list remains in front. The task detail content and actions require deliberate padding. Use «Завершить» / «Задача завершена» for task completion and reserve «Закрыть окно» for closing a detail dialog.


### Task UI regression fix

A task UI regression was traced to an accidental literal `\\n` sequence in `task-ui.js`, which caused a JavaScript parse failure and disabled all task-related initialization on pages using that script. The source was corrected; the client-card task action now also consistently uses «Завершить».

### Task type labels

Task type codes are internal values: `general` = ordinary/general task, `renewal` = insurance renewal/prolongation, `follow_up` = contact/follow-up. Never expose raw codes like `general` in the user-facing UI; display Russian labels. Task completion actions use «Завершить», while «Закрыть окно» is reserved for closing a task detail dialog.


### Upcoming task interaction

The dashboard «Ближайшие задачи» block now uses clickable task rows that open the existing task detail dialog. No task action buttons are shown in this compact preview block.


### Next domain slice: vehicles

The next implemented domain slice is a reusable vehicle foundation for the main OSAGO/KASKO workflow. Vehicles have a dedicated table and client-card CRUD. The vehicle record is not treated as the legal owner/policyholder/driver; those roles remain request/policy participant data.


### Vehicle identification rules

VIN is optional and must not be the sole assumed vehicle identifier. The reusable vehicle record supports VIN, body number and chassis number. ГРЗ and STS are optional because new vehicles can exist before registration. Passport data supports both paper PTS and electronic PTS (ЭПТС).


### Vehicle document validation rules

Vehicle documents are modeled with explicit series/number/issue-date fields. Standard PTS, ЭПТС and STS formats are validated; issue dates are mandatory when those documents are present. VIN remains optional and excludes I/O/Q. A stored special-document mode is available for ПСМ and foreign vehicles to bypass standard series/number masks while retaining document information.


### Vehicle compatibility and catalog refinement

Manual verification exposed that strict vehicle input validation must not be reused for database reads: a previously stored non-canonical PTS series caused the client vehicle GET endpoint to fail with HTTP 500. VehicleCreate remains strict for new/edited data, while VehicleRead is intentionally tolerant of legacy persisted values. Migration 0010 normalizes common legacy Latin-lookalike document series and PTS type labels.

ГРЗ now accepts digits plus only the Russian plate letters А, В, Е, К, М, Н, О, Р, С, Т, У, Х and their Latin look-alikes A, B, E, K, M, H, O, P, C, T, Y, X. Whitespace is removed during normalization.

Cars Base is now the selected vehicle make/model catalog source for the editor. The public /full endpoint provides an aggregated mark -> model tree without a token; the CRM accesses it through its own API route and caches the normalized catalog in-process for 24 hours. Manual make/model entry remains allowed when the external catalog is unavailable.


### Global client search

The dashboard now has a global client search that queries the local API and can find clients by full/partial name, phone number, VIN and registration number. Phone formatting is normalized for matching, and Russian/Latin look-alike registration letters are treated as equivalent. Results link directly to the client card.

The search is intentionally implemented in the CRM service/API layer rather than in browser-side filtering of the client list, so it can cover identifiers stored in related vehicle and client-contact tables and remain usable as the client dataset grows.
## Current domain slice: insurance requests

The next implemented backend foundation is the insurance request/case layer. Migration 0011_request_foundation adds requests, request_participants, insured_objects, and request_objects.

The request model deliberately separates the primary/requesting CRM client from insurance-specific participant roles. Roles such as owner, policyholder, driver, insured, beneficiary, borrower and co-borrower are attached to request_participants, not to Client or Vehicle.

The first insured-object implementation wraps reusable Vehicle records in insured_objects and links them to requests through request_objects. The API currently exposes vehicle object links; property/travel/other object types can be added without changing the request-to-object relationship.

Backend/API endpoints now support request listing, creation, detail/update, participant add/remove, and vehicle-object link add/remove. Calculation attempts, quotes, policy issuance, and the request UI are still deferred to the following slices.


### Current vehicle sharing model

Vehicles are now standalone reusable objects rather than being owned by a single client row. Migration 0012 introduces `client_vehicle_links` and migrates existing `vehicles.client_id` associations before removing that column. A single vehicle can therefore be linked to several client cards without duplication.

The client vehicle list includes direct links plus vehicles visible through one-hop client relationships. Related visibility is derived at query time; a user can explicitly link an existing vehicle to make the association direct. Removing a client-vehicle link does not delete or archive the reusable vehicle.


### Current product/UX agreements after request and vehicle manual verification

- Insurance request default end date: when a new request starts on a chosen date, default end date is one year minus one day (for example, 05.10.2026 → 04.10.2027). The user may manually override the end date; subsequent start-date changes should only recalculate it while the end date is still untouched/automatic.
- Automatic request title should remain concise: insurance type + last name + first name, without patronymic (for example, «ОСАГО — Иванов Иван»).
- Vehicle selection in the request dialog should read naturally left-to-right: vehicle description first, selection control on the right. Vehicle title uses «Марка Модель, год», with a comma before the year.
- Reusable vehicles are shared objects for CRM convenience and deduplication. One vehicle can be linked to multiple client cards, and a one-hop family/related-client association may make a vehicle visible in another client card without creating a duplicate. However, **OSAGO request vehicle selection is owner-specific**: only vehicles directly linked to the selected owner are offered; vehicles inherited through family/related-client visibility are never used for the request's vehicle choice. The user can make a CRM association direct with «Связать существующий» / «Связать с моей карточкой».
- The client card should provide a direct «Связать существующий» vehicle action with global vehicle search by make/model, registration number, VIN, body number or chassis number. Unlinking a client-vehicle association must not delete the reusable vehicle or other client associations.
- Section headers/actions in the client card should have visible breathing room from the list/content below. Paired action buttons such as «Связать существующий» and «+ Автомобиль» should have equal dimensions.
- Checkbox rows should follow reading order: checkbox on the left, then a dash, then the explanatory text. Primary-contact checkbox and star should stay visually aligned on one line.
- UI color/theming is not a current isolated task. While developing, fix clear usability/alignment issues as they appear; after the main CRM domains are functional, do one consolidated visual/design-system pass across the whole interface so colors, status states, typography and component styling are consistent.


### Current OSAGO request data slice

Migration 0013 adds `requests.product_data_json` as JSONB for product-specific request parameters. The first OSAGO payload is validated and normalized through the application schema and currently captures driver admission mode, usage purpose and usage period in months. Insurance territory is not entered manually; the insurer is expected to determine it from the owner's address.

Driver-specific OSAGO data is kept on `request_participants.role_data_json` when the participant role is `driver`. The first supported fields are driver's license series, number and issue date; partial entry is rejected so a saved driver license record is internally complete.

The request UI now exposes the OSAGO parameters section and automatically shows driver-license inputs for driver participants. This data is request-specific and is deliberately kept separate from the reusable Client and Vehicle records. Calculation attempts and quotes remain the next domain slice.


### Current OSAGO refinements after first manual-design review

- Driver license data now requires at least one category-specific experience start date (A/B/C/D) when driver data is entered. License issue date remains stored when available as supporting document data.
- `category_experience_start_dates` stores the driver's separate experience start dates for A/B/C/D. There is no generic overall experience field.
- Manual OSAGO insurance territory was removed from the request form and payload because territory should be determined by the insurer from the owner's address rather than entered independently by the agent.
- OSAGO usage periods are now 3, 4, 5, 6, 7, 8, 9 months, or «10 и более»; the last option is stored as 12 months for a full-year calculation.

### Current vehicle category and request experience model

Vehicles now contain a `vehicle_category` field with four supported values: A, B, C and D. This is stored on the reusable vehicle record because the vehicle category determines which driving-experience date is relevant for an OSAGO request.

Driver history is category-specific. The previous generic/overall experience field has been removed. Drivers store start dates separately for A/B/C/D when those categories exist. When an OSAGO request selects a vehicle, the request service derives `application_experience_start_date` from the vehicle category and the driver's matching category date. The request UI shows this as a read-only «Стаж для заявки» field and does not allow manual editing.

The derived request snapshot is the field intended for future insurer/aggregator form automation, while the category-specific dates remain the historical source data.

### Request ↔ Task implementation — 2026-10-07

The previously agreed semantic link between insurance requests and operational tasks is now implemented.

- Task.request_id is nullable: a task may remain client-only or be attached to a specific insurance request.
- The database relation uses ON DELETE SET NULL. This is deliberate because request deletion is currently allowed in the MVP, while a task is an independent operational/history object and must not be deleted implicitly with its request.
- When a task is created or edited with request_id, the service derives client_id from the request when the client is omitted.
- If both client_id and request_id are supplied, they must belong to the same CRM client; mismatches are rejected.
- Tasks can be filtered by request_id through GET /api/tasks?request_id=....
- Task detail/edit UI shows and edits the linked request.
- The request UI shows tasks linked to the request and provides a direct «+ Задача» entry point.
- Creating a Request still does not create a Task automatically. A task exists only when there is a concrete agent action.
- This relation is intentionally one request → many tasks. A future task may later gain additional domain links (policy, renewal, document, etc.) without changing the meaning of Request itself.



### Task creation from insurance request — 2026-10-07

When a task is created with a selected insurance request, the task form now derives a renewal schedule from the request start date: task start = 30 calendar days before insurance start, task due = 1 calendar day before insurance start, task type = renewal («Пролонгация»), recurrence = annually («Ежегодно»). These values are defaults only and remain manually editable.

The task creation flow also clears the temporary `newTask`, `clientId`, and `requestId` URL parameters before reloading after a successful save. This prevents the dashboard from reopening a fresh task dialog automatically after the user has just created a task.

### Dashboard and client-row action fixes — 2026-10-07

- The dashboard task buckets were corrected:
  - «Требует внимания» now contains only open tasks whose due date has passed or whose start date has arrived.
  - «На сегодня — задачи» contains tasks due today.
  - «Следующие 7 дней» covers tomorrow through seven days from today and deliberately excludes today.
  - Dashboard counters follow the same date boundaries.
- The client-list «Заявка» action now opens request creation directly instead of opening the client editor first.
- After a request is saved, the UI returns to the client card and refreshes its request list so the newly created request is immediately visible.
- The client-list «Задача» action now opens an in-place task creation modal instead of navigating to the dashboard. The selected client is preserved; request selection can still prefill the renewal schedule.



# Development log — 2026-10-07 — dashboard/request creation fixes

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


### DaData optional integration — 2026-10-08

- Approved for implementation as an **optional integration provider**.
- Initial scope is deliberately limited to two DaData suggestion APIs:
  - address suggestions: `/suggest/address/`;
  - passport issuing authority by subdivision code: `/suggest/fms_unit/`.
- DaData `car_brand` is **not** included because the CRM already has a car-brand source/service and there is no reason to duplicate that integration now.
- The integration must remain optional: without an API key, the CRM continues to work normally and users enter data manually.
- The DaData API key must remain server-side/local configuration; it must never be embedded in browser JavaScript or committed to the repository.
- Recommended flow: browser → local CRM API/service → DaData provider. The provider is an integration adapter behind the CRM boundary, not a direct browser dependency.
- Address suggestions should use debounce, minimum input length and repeated-query deduplication to conserve the shared daily suggestion quota. Selection should preserve useful structured DaData fields for later insurance calculations, while manual entry remains supported.
- Passport FMS suggestions should use the passport department code and return the issuing-authority name for the client passport field.
- Future Settings UI should expose DaData configuration (enable/disable, API key handling, connection test), but configuration UI can follow the first working provider slice.
- This integration belongs to **Stage 2 — reusable client/application data** and should be implemented before insurer/aggregator calculation connectors because address/document enrichment is a prerequisite for normalized request snapshots.

## Verification
Before manual browser verification run:
```
git pull
pytest -q
.venv\Scripts\python -m ruff check .
```
Then press **CTRL+F5** in the browser.
## UI wishlist / future

- Add **API connectors to insurers and insurance aggregators** for automated insurance quote/calculation requests. This is a future integration layer: the CRM should prepare/normalize request data, send it through a connector, receive calculation results/offers, and preserve the result in the CRM. Connector-specific authentication, field mappings, retries, rate limits, and insurer/aggregator differences should remain behind the integration boundary.
- Add bottom-left sidebar controls: **Настройки** (gear icon is acceptable) and **Выход**.
- **Выход** should provide a normal user-facing way to stop the local CRM application, so the user does not need to return to the terminal and press Ctrl+C.

## Client identity data — 2026-10-07
- Added nullable passport fields to Client: passport series, number, issue date, issued by, and department code.
- Passport data is shown in the client card and included in the client API create/update/read flow.
- Existing clients are not forced to fill passport data yet; later policy/issuance workflow can make the required identity fields mandatory at the appropriate stage.
- Migration: 0018_client_passport.
## Regression fixes — 2026-10-07
- Request creation was failing in the browser because `saveRequest()` existed but the request form had no `submit` event binding. The handler is now explicitly bound.
- Global request creation now explicitly refreshes insurance phone/email after selecting the client.
- Client passport fields were present in model/schema/UI but were not copied by `services/clients._apply_client_data()`. Passport fields are now persisted on create/update.
- Added `tests/test_ui_regressions.py` to guard these three failure modes.

### GitHub recovery and passport cache-busting — 2026-10-07

- GitHub repository access is responding normally again after the earlier write failures. Branch `crm-foundation` was reachable and the repository write path successfully accepted a commit.
- The client page had no cache-busting query on `app.js`, so a browser could continue running an older JavaScript bundle even though passport load/save code was already present in the repository.
- Added `?v=20261007-3` to the client-page `app.js` script URL. This change intentionally touches only client-page asset loading; request creation code was not modified.
- Commit: `2e41003b05de25cb9eb1a61c8259dacfb7fd6a11`.
- Next verification on Windows: `git pull`, `alembic upgrade head` if migrations are pending, `pytest -q`, `.venv\\Scripts\\python -m ruff check .`, then browser **CTRL+F5** and verify passport save/reload on a client.


## Driver license history — 2026-10-08

- Driver licenses are a separate historical entity, not fields on Client. A client may have multiple driver license records; only one may be marked current.
- Migration 0019 adds `driver_licenses` and `driver_license_categories`. A PostgreSQL partial unique index enforces at most one current license per client.
- A driver license stores document-level data: Russian/foreign flag, country for foreign documents, series/number, issue/expiry dates, issuing authority, holder name as shown on the document, and notes.
- Categories are separate child records. Each category stores its own experience start date, optional expiry date, and restrictions. This preserves the real driving-history date when a physical license is replaced.
- Creating a new current license automatically marks the previous current license as historical instead of overwriting it. Historical records remain available through the client driver-license API.
- Existing OSAGO request driver data remains request-specific snapshot data. The reusable client driver-license history does not replace the request snapshot yet.
- API endpoints added:
  - `GET /api/clients/{client_id}/driver-licenses`
  - `POST /api/clients/{client_id}/driver-licenses`
  - `PUT /api/driver-licenses/{license_id}`
- Driver-license deletion is explicitly user-initiated through the client card with confirmation `Точно удалить?`. This is currently allowed because the user requested a destructive action for correcting/removing an erroneous VU record; category rows are removed with the parent. Historical VUs are otherwise preserved by default and replacement never overwrites the previous record.
- The client card now exposes the current VU and historical VU list, plus an explicit «Новое ВУ» flow. Creating a new current VU demotes the previous current document instead of overwriting it.
- Added schema/model regression tests in `tests/test_driver_license_history.py`.
- The current UI slice exposes current VU and historical VU records in the client card. Replacement is performed through «Новое ВУ», which creates a new record rather than overwriting the previous document.


## Driver license UI fixes — 2026-10-08
- Fixed client-card save regression: the VU editor lives inside the client form, so its hidden required fields were participating in the parent form's browser validation. VU fields are no longer required at the client-form level; VU validation remains server-side when saving the VU itself.
- Added GET /api/driver-licenses/{license_id} so the «Изменить» action can load an existing VU before editing.
- When creating a new VU, category experience dates are prefilled from the current VU (or the most recent historical VU if no current record exists). The dates remain stored as the new VU's own category history and can be edited.
- For a new non-foreign VU, «Страна выдачи» is automatically set to «Россия». The field remains visible even when «Иностранное ВУ» is unchecked, per current UX decision.
- A new VU automatically receives the client's current last name, first name, and middle name. Existing VU records keep their stored holder name, preserving historical identity when the client name changes later.
- Removed «Кем выдано» from the VU editor UI and stopped sending it from the browser. The existing nullable backend field is retained for now to avoid an unnecessary destructive schema change.
- Bumped the client app.js cache-busting version to ensure the fixes are loaded after browser refresh.


## Driver license actions — 2026-10-08
- «Изменить» now edits the already loaded VU record from the client card instead of making a second detail fetch. This removes the dependency that caused the edit button to fail in the browser.
- Restored the VU number placeholder `000000`.
- Added «Удалить» for each VU with browser confirmation exactly `Точно удалить?` before deletion.
- Added DELETE `/api/driver-licenses/{license_id}` and the corresponding service operation. Category records are removed with the parent VU through the existing delete-orphan/CASCADE relationship.


## Driver license delete fix — 2026-10-08
- Changed the VU DELETE endpoint to return an explicit JSON success response instead of HTTP 204, avoiding ambiguity in the local browser/server path.
- After a successful delete, the client card removes the deleted VU from the already loaded list immediately and rerenders the list.
- Client app.js cache-busting version bumped to `20261008-3` so the browser receives the corrected delete handler.


## Driver license validation UX — 2026-10-08
- Driver license validation errors are translated to Russian for relevant fields (date, series, number, foreign country).
- Invalid VU fields are visually highlighted and focus moves to the first invalid field.
- VU fields remain non-required at HTML level because the editor is nested inside the client form; validation runs when «Сохранить ВУ» is pressed.


## Driver license validation fix — 2026-10-08
- Fixed client-side Russian VU series/number validation: the digit patterns now correctly accept 4-digit series and 6-digit number values.
- Previously the JavaScript pattern was over-escaped, so valid values such as `9999` and `002001` were incorrectly marked as invalid together with a missing issue date.
- No database migration required.


## Driver license date normalization — 2026-10-08
- Driver license date values are normalized before API submission, including issue date, expiry date, and category A/B/C/D experience-start dates.
- Russian `DD.MM.YYYY` values are converted to API-compatible `YYYY-MM-DD` before sending.
- Server-side date validation errors are mapped to the specific VU date field and shown in Russian instead of exposing the raw Pydantic separator error.


## Development checkpoint and roadmap — 2026-10-08

### Current implementation status

The project has moved beyond the initial CRM foundation. The following vertical slices are implemented and manually verified to the extent recorded in this journal:

1. **Application foundation**
   - Local-first FastAPI application with PostgreSQL, SQLAlchemy and Alembic.
   - Server-rendered Jinja2 + vanilla JS/CSS web UI.
   - Windows development/run workflow established.

2. **Client CRM**
   - Client create/read/update/list.
   - Insurance contacts and communication channels.
   - Russian phone mask, canonical storage, duplicate lookup and email validation.
   - Family/related-client relationships.
   - Passport data.
   - Reusable vehicles and client-vehicle links.
   - Historical driver-license records with category-specific experience dates.

3. **Operational work**
   - First-class tasks.
   - Annual recurrence with calendar-year arithmetic.
   - Dashboard attention/today/next-seven-days buckets.
   - Task ↔ Request relation.
   - Request-linked renewal-task defaults.

4. **Insurance request foundation**
   - Request/case entity separate from Client and Task.
   - Participants and insurance roles.
   - Reusable insured objects / vehicles.
   - OSAGO-specific parameters and validation.
   - Request-specific driver snapshot.
   - Derived application driving-experience date.
   - Request creation/editing and task linkage.

5. **Current domain boundary**
   - We do **not** yet have calculation attempts, quote/offer records, policies, payments, document storage, reusable addresses, renewal records tied to real policies, or insurer/aggregator API connectors.
   - These missing entities are intentional next-stage work, not unfinished pieces of the current client/task/request slice.

### Recommended development stages from this checkpoint

#### Stage 2 — Complete reusable client/application data

Goal: make a request sufficiently complete to be handed to a calculation provider without re-entering basic data.

Priority:
- reusable client addresses with history (implemented in migration 0020 and client API/UI);
- reusable client document metadata for supporting/vehicle documents only (migration 0021 plus migration 0022 removes passport registry rows; current passport remains on Client);
- identity/document selection and request snapshots;
- missing request data needed for policyholder/owner processing;
- document status / missing-document checklist where it directly supports a request.

Do not build a generic document warehouse first. Start with the documents and address data that are actually needed by insurance applications.

#### Stage 3 — Calculation and offers

Goal: represent the real insurance-calculation workflow inside the CRM before integrating external providers.

Introduce:
- calculation attempt;
- provider/insurer/aggregator identity;
- calculation status, timestamps and error/result metadata;
- quote/offer;
- several offers per request;
- selected/rejected offer and refusal reason;
- preservation of the calculation snapshot used for each attempt.

This creates a stable internal model for both manual calculations and future API connectors.

#### Stage 4 — Insurer and aggregator connectors

Build the integration boundary only after the normalized request/calculation model exists.

- Connector interface independent of a specific insurer.
- Field mapping from CRM request snapshot to provider payload.
- Authentication/configuration kept outside core domain objects.
- Timeouts, retries, rate limits and provider-specific errors isolated in the connector layer.
- Store raw/provider response references and normalized offers in CRM.
- Start with one real provider vertical slice end-to-end before implementing many connectors.

#### Stage 5 — Policy, payment and renewal

After offers exist:
- issued policy;
- policy documents;
- payment/payment-confirmation records;
- policy status and dates;
- renewal record linked to the actual policy end date;
- renewal tasks generated from policy dates rather than generic annual recurrence.

This is where the current task recurrence foundation becomes policy-aware.

#### Stage 6 — Automation and integrations

- n8n workflows through the local API;
- inbound Telegram/MAX/WhatsApp identification;
- automatic request creation/enrichment;
- provider notifications and payment events;
- event/audit trail.

n8n remains optional and must not become a dependency of the core CRM.

#### Stage 7 — Productization

Only after the main domain workflow is stable:
- Settings screen;
- user-facing Exit/stop mechanism;
- backup/restore;
- installer;
- bundled frontend/assets;
- PostgreSQL installation/configuration strategy;
- optional desktop wrapper.

### Deliberately deferred

- Gantt view: GitHub issue #2; useful after task grouping/dependencies/milestones exist.
- Heavy local AI: not a current dependency.
- pgvector/semantic search: optional.
- Large visual/design-system pass: do after the main domain workflow is functional.
- Broad multi-user permissions: not needed for the initial one-user installation.


## Client card address-first workflow and save feedback — 2026-10-12

- The address editor can now be opened for a new, not-yet-persisted client. Saving the address first validates the required client fields and insurance contacts, creates the client in the API, then saves the address and keeps the modal open.
- Address saves show a short toast clarifying that the address is persisted independently and the bottom button is still required for later edits to the client's main fields.
- Added a shared transient toast component/style for visible save feedback.
- Manual verification still required after pulling; watch for client form validation and duplicate-submit behavior when saving the first address.

## Client address history and optional DaData adapter — 2026-10-12

- Added a separate ClientAddress entity rather than flattening address fields onto Client. Address records preserve history, and the database permits only one current address per client.
- Address records retain the display string, FIAS/KLADR identifiers, postal code, region/city identifiers, settlement/street/house/flat, coordinates, source and timestamps.
- Added API/service operations to list, create, update and delete client addresses. The client card now exposes address history and manual entry.
- Added an optional server-side DaData adapter for address suggestions and FMS-unit (passport issuer) suggestions. Browser code calls the local CRM API; the DaData key is read from local configuration and never returned to the browser.
- Configuration: AUTO_INSURER_DADATA_ENABLED and AUTO_INSURER_DADATA_API_KEY. No key or disabled integration returns no suggestions; upstream failure is isolated from manual entry.
- Added initial address schema tests. This slice is not considered verified until the user pulls the changes, runs migrations/tests/Ruff, and manually checks the client and request workflows.

### Checkpoint log reference — 2026-10-08

A dated continuity checkpoint is recorded in `docs/DEVELOPMENT_LOG_2026-10-08_CHECKPOINT.md`. It captures the completed foundation, documentation audit, current staged roadmap, deliberate deferrals and the recommended next vertical slice.


## Client identity and phone input validation — 2026-10-12

- A client must have at least one recognizable name component: first name or surname. Patronymic remains optional; requiring either surname or patronymic in addition would be unnecessarily restrictive for inbound contacts where only a preferred/given name may be known.
- The phone country code `+7` is a fixed visual prefix outside the editable input. The input contains only the ten national digits with a local formatting mask; the canonical saved phone remains `+7XXXXXXXXXX`.
- Client save and address-first creation both validate the first-name-or-surname rule before making the API request. Backend validation should also enforce this invariant so non-browser API clients cannot bypass it.
- Phone validation message now asks for ten digits and explains that `+7` is already shown separately.


## Follow-up fixes — address hint, phone mask and name highlighting — 2026-10-12

- The new-client address list now says that an address can be added before saving the client; the same hint is restored when opening a blank client form.
- The dedicated phone-mask compatibility script formats only the ten national digits and no longer adds `+7` to the editable input. The fixed `+7` prefix remains in the separate UI element. Cache keys were bumped for the scripts and stylesheet.
- First name or surname validation now marks both fields with `.field-invalid` and clears the error as soon as either field is populated.
- Follow-up verification still required on Windows; server-side schema validation for the name rule remains to be added/confirmed.


## Extra client contacts, client archive action and vehicle-link wording — 2026-10-12

- Every dynamically added phone contact receives the same separate fixed `+7` prefix as the initial phone field. Switching that row to email removes the prefix; switching back to phone restores it.
- Added a confirmed client deletion action implemented as soft-archive via `archived_at`, not physical database deletion. This keeps historical request/task and family/vehicle references intact while hiding the client from active lists. The confirmation explains that history and links are retained.
- Changed the inherited-vehicle action to «Связать с этой карточкой». The vehicle section clarifies that a CRM association does not change the legal owner; ownership is specified separately in an insurance request.


## Mandatory chat handoff rule — 2026-10-12

At every significant development milestone, the assistant must proactively recommend moving to a new chat rather than waiting for context limits. Before asking the user to move, the assistant must:
1. Update this context document with the current implementation state, architecture decisions, known limitations, and next priorities.
2. Update the development checkpoint/log with completed work, test results reported by the user, relevant commits, and unresolved issues.
3. Update the roadmap/wishlist when priorities or new ideas change; keep wishlist ideas separate from active tasks.
4. Prepare one self-contained, copy-ready handoff message for the assistant in the next chat. It must identify the repository and branch, name the context/log files to read, state the latest verified state and last relevant commit, preserve key constraints, and specify the next step.
5. Tell the user clearly that this is a good point to open a new chat and copy the prepared handoff message.

Do not recommend a handoff on every tiny change; use meaningful milestones, completed vertical slices, substantial context growth, or before switching to a new major development phase. Never claim tests passed unless the user or an actual tool run confirms it. GitHub source and project documents are the durable source of truth; chat memory is supplemental.

## Latest handoff checkpoint — 2026-10-12

- User confirmed the client-form fixes are working.
- User reported 130 passed in 1.82s and subsequently confirmed ruff check . passes after import ordering was corrected in src/auto_insurer/services/clients.py.
- Import-order fix commit: d7972dc.
- Current working branch: crm-foundation; repository: evg1394/auto-insurer.
- Next chat should reread this document and the checkpoint log, inspect the current branch/working tree, and continue from the documented roadmap instead of assuming a new feature. At a significant milestone, prepare another handoff using the rule above.


## Reusable client documents — implementation checkpoint

- Added `ClientDocument` metadata model and migration `0021_client_documents` on the feature branch `feature/client-document-registry`.
- Migration backfills legacy client passport fields into a current `passport` document while preserving the original client columns.
- Supported types: passport, STS, PTS, ePTS, insurance policy, mortgage document, credit agreement, EGRN extract and other supporting documents. Driver licences remain in the dedicated `DriverLicense` model and are intentionally excluded from the generic document types.
- STS/PTS/ePTS metadata must reference a vehicle linked to that client; current-record uniqueness is scoped per personal document type or per client+vehicle+document type, so multiple vehicles are supported.
- Added API endpoints to list, create and update metadata for supporting/vehicle documents under a client. Replacing a current supporting document can preserve its former record as history. Passport is not accepted by the registry API.
- Not included yet: client-card UI, binary upload/file storage, and request document selection/snapshots. Those are the next connected steps; do not describe this backend foundation as a completed user-facing document workflow.
- The feature branch was authored through GitHub tools and has not been executed against the local Windows/PostgreSQL environment. Run migrations, pytest and Ruff locally before merging.


## Client document registry UI — 2026-10-14

- Added a «Документы клиента» section to the client card with current/history labels, add/edit flows, document type selection, vehicle selection for STS/PTS/ePTS, issue/expiry dates, issuer, notes and current-record flag.
- Added `src/auto_insurer/web/static/client-documents.js`; the client page loads it with a cache-busting key. Styles were appended to `app.css`, with its cache key bumped.
- The UI uses the existing client-scoped document API. It does not upload binary files; the editor explicitly communicates that only document metadata is stored at this stage.
- Passport fields are stored directly on Client. Existing client cards show a compact passport summary with an explicit «Изменить» action; new-client cards show the fields immediately. No passport history is stored.
- Added `tests/test_client_document_ui.py` for template and UI/API wiring. These are authored but **not yet run locally**.
- Last user-confirmed backend verification before this UI work: migration 0021 applied successfully, `134 passed in 1.20s`, Ruff passed. This does not verify the new UI/service synchronization changes.
- Next: pull the latest branch on Windows; run Alembic upgrade, pytest and Ruff; then manually verify new-client passport entry, existing-client passport summary/edit/save, and adding/editing STS, PTS/ePTS. Do not test passport history because it is intentionally removed. Preserve the user's local modification to `tests/test_ui_regressions.py`.
- After this slice is verified, continue to request document selection and immutable request snapshots. File upload/storage remains a separate future slice.


## Passport UX simplification — 2026-10-14

User decision: passport history is not needed. Store only current passport fields directly on the Client record; do not create passport rows in `client_documents` or preserve old passport values. New-client form shows passport inputs immediately. Existing-client card shows a compact read-only passport summary and an explicit «Изменить» button that reveals the inputs. Keep the reusable document registry for other supporting and vehicle documents only. Existing legacy passport columns remain the source of truth; migration 0022 removes redundant passport rows created by migration 0021 without changing those columns. Driver-license history remains unchanged. User reported addresses, driver licences, and main client saving were working; preserve those workflows.


## Request data snapshots — 2026-10-19

- Started Stage 2 on branch `feature/request-data-snapshots` based on the locally verified client-document registry feature.
- Added migration `0023_request_data_snapshots` and the `RequestDataSnapshot` model. Each request has immutable, monotonically versioned snapshot records with JSONB payloads; the unique request/version constraint prevents duplicate versions.
- Added `POST /api/requests/{request_id}/snapshots` to capture a new version and `GET /api/requests/{request_id}/snapshots` to list versions. Creating a snapshot never overwrites older versions.
- The initial payload captures request/product fields, the primary client identity/passport, active contacts, address history, driver-license history and categories, supporting document metadata, current request participants with role-specific data, and linked vehicle data. File bytes are deliberately not copied into JSON snapshots; file storage is a later slice.
- Added regression checks in `tests/test_request_snapshots.py`. The user ran the local migration and verification workflow on Windows/PostgreSQL: Alembic upgrade completed, pytest passed (139 passed before the final Ruff-only import cleanup; the user subsequently confirmed tests and Ruff both passed), and the application starts locally.
- Snapshot creation is wired into the request form after request fields, participants, and the insured vehicle association have been saved. The request form leaves the modal open and shows an error if snapshot creation fails.
- Manual Swagger verification passed: POST creates a new version, GET returns versions in order, and changing the client's address afterward leaves prior snapshots unchanged. The user verified the current address via `/api/clients/{client_id}/addresses`; it differed from the address frozen into versions 1 and 2.
- User has now verified through the browser that saving the request created versions 3 and 4 and that versions 1 and 2 retained their original data. This confirms the UI save flow creates sequential snapshots without overwriting prior versions.
- Remaining limitation: the database enforces uniqueness of `(request_id, version)`, but append-only immutability is enforced by application behavior rather than a database trigger/permission boundary. The app currently exposes only list/create snapshot operations; do not claim protection against privileged direct SQL edits.
- Completed on branch `feature/request-document-selection`: request-level document selection and inclusion of selected document metadata in future request snapshots. Selection is optional; binary file storage remains separate. See the 2026-10-19 development log for implementation details and verification status.
- Next recommended slice: define calculation attempts and quote/offer records on top of the normalized request snapshot, before connecting any insurer API.


## Request document selection — regression hardening (2026-10-19)

- Prevented a failed or still-pending document-list request from silently submitting an empty selection and clearing previously saved request-document links. The request form now blocks submission until document loading succeeds and provides a retry action.
- Added a regression assertion to `tests/test_request_snapshots.py`. JavaScript syntax was checked through the repository connector. Python tests, Ruff, Alembic migration, and browser checks remain unverified until run in the local Windows/PostgreSQL environment.


## 2026-10-19 ? Calculation and quote model started

- New branch `feature/request-calculations-quotes` is based on `origin/feature/request-document-selection`; earlier Draft PRs remain unmerged.
- Added migration `0025_calc_quotes` for provider-neutral `calculation_attempts` and `insurance_quotes` tables.
- A calculation attempt requires a saved request snapshot and copies its JSON payload so later edits do not change the data used for that attempt.
- Multiple quotes can be recorded against one attempt. Quotes keep insurer/product identifiers, premium/currency, validity, provider details and status.
- Added API for listing/creating attempts, listing/creating quotes, and selecting/rejecting/expiring quotes. Rejection requires a reason; selecting an offer clears any previous selection for the request.
- This is the backend foundation only: no insurer/aggregator API connector and no quote UI yet.
- Local migration currently applied at `0025_calc_quotes`. At the completed backend checkpoint, 149 tests passed and Ruff passed; the Alembic head is `0025_calc_quotes`.
- Preserve the user's pre-existing local formatting-only change in `tests/test_ui_regressions.py`.

Next: wire a minimal request UI section to show attempts/offers and allow manual quote entry and decision, then verify the workflow in the browser. Do not merge Draft PRs without explicit user permission.

## Issued policy foundation ? 2026-10-22

- Branch `feature/issued-policies` starts from `origin/crm-foundation` at `555455d` (PR #15 already merged).
- Added migration `0026_issued_policies`, an `IssuedPolicy` model, validation/read schemas, service and request-scoped list/create API endpoints. A policy record is intentionally separate from a quote: selecting a quote does not mark a request as issued; recording an issued/active policy is the explicit issuance event.
- Policy records retain their client reference and survive request/vehicle/quote deletion with nullable historical links where appropriate. Client deletion is restricted while policy records refer to it. The schema captures policy number, insurer/product, premium/payment state, issue date and effective start/end dates.
- Initial verification against the branch source: 168 tests passed; Ruff passed. The shared local virtualenv is editable-installed against the original project, so tests for this worktree must set `PYTHONPATH=D:\AutoInsurer\auto-insurer-policy\src` to ensure they import the worktree source. Database migration/browser verification is still pending.
- Next: add a request-card UI for listing and manually recording policies, then implement scheduled stale calculation/quote cleanup based on policy effective start dates. Preserve the business rule: future-start policies do not invalidate quotes early; on/after effective start, stale calculations/quotes for that request are deleted automatically regardless of payment status, while client, vehicle, request and issued-policy records remain.


## Automatic stale calculation cleanup ? 2026-10-22

- Branch `feature/stale-calculation-cleanup` builds on merged policy foundation and UI (PRs #16?#17).
- Adds `requests.needs_fresh_calculation` and migration `0027_stale_calc_marker`.
- A periodic background worker runs at application startup and every hour. For a request with a policy, it preserves all quotes/calculations until at least one policy effective start date arrives; then removes calculation attempts dated on/before the earliest effective policy date. For a request without a policy, an elapsed request start date triggers the same cleanup and sets the fresh-calculation marker. New attempts created after the cutoff remain intact; creating a new attempt clears the marker.
- Deleting an attempt cascades to its quotes; issued policy/client/request/vehicle records are not deleted. Scheduled cleanup is retried after errors and logs failures.
- Regression tests cover future-policy retention, cleanup after policy effective date, and the no-policy recalculation prompt. Local DB migration and browser verification remain pending. Offline Alembic SQL generation is blocked by the older `0021_client_documents` migration's assumption of a live database result, so do not treat offline generation as a migration validation.


## Verification update ? 2026-10-22, after PR #18

- The local PostgreSQL database was upgraded successfully from `0025_calc_quotes` through `0026_issued_policies` to `0027_stale_calc_marker` using the isolated `auto-insurer-stale-cleanup` worktree and a temporary copy of the local `.env`. The temporary `.env` was removed afterward; the original project folder was not modified.
- Post-migration verification on the cleanup branch: `pytest -q` ? 172 passed; `ruff check .` passed; `node --check src/auto_insurer/web/static/request-ui.js` passed. Four FastAPI deprecation warnings remain because the cleanup worker uses `on_event`; converting to a lifespan handler is a small follow-up quality improvement.
- Browser-level manual verification is still outstanding for the new issued-policy form and the stale-calculation warning/cleanup behavior. The cleanup logic is covered by unit tests for future-policy retention, effective-date cleanup, and recalculation prompting.


## UI checkpoint ? 2026-10-23

- Dashboard (`/`), clients (`/clients`) and pipeline (`/pipeline`) are the current working UI baseline. Shared theme controls are available on all three pages; Gloss / Glass uses static selectable gradients only, with no animated background.
- Cards toggle on the clients page: fixed on 2026-11-10, see `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`.
- Theme settings labels and gear icon have been normalized across pages; theme asset cache version is bumped to `20261023-8`.
- Latest theme settings/icon work merged in PR #29 (`bed2a2c`). Last full verification: 182 tests passed, Ruff passed, `node --check src/auto_insurer/web/static/theme.js` passed, and `git diff --check` passed.
