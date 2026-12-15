# Client cards view fix — 2026-11-10

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

## Audit baseline (stage 0)

- Branch `crm-foundation` @ `c7ad5c6`: 182 tests passed, Ruff clean, all static JS passes `node --check`, `git diff --check` clean. Tests do not need PostgreSQL.
- The «Карточки» toggle was not "missing": the card layout CSS and toggle existed (commit `940b60a`) but did not work.

## Defects found and fixed

1. `theme.js` called an undefined `storage.get/set` (the helper is named `store`). The script threw a `ReferenceError` while initialising the toggle, so clicking «Карточки» did nothing.
2. Client search sets `row.hidden`, but the cards layout sets `display: grid` on `tr.client-row`, which overrides `hidden`. Search therefore did not filter in the cards layout. Added `[hidden]` overrides.
3. Added a «Ничего не найдено» row (`#client-search-empty`) shown when search matches nobody, in both layouts.

## Tests

- New `tests/test_client_cards_view.py` + `tests/js/client_view_harness.js`: run the real `theme.js` and the real search handler against a minimal fake DOM (Node only). The old test only checked that strings were present, which is why the bugs were not caught. All new tests fail on the previous code.
- Also verified manually in headless Chrome against the real template, CSS and scripts: toggle, persistence, search in both layouts, empty result.
- Final: `pytest -q` 189 passed, Ruff clean, `node --check` clean, `git diff --check` clean.

## Known remaining

- Gloss (dark) theme and phone width were not visually reviewed for the cards layout.
- Stale `?` characters in older docs are corrupted non-ASCII text from earlier edits; not rewritten here.
- No CI in the repository yet.
- Next: Stage 2 audit of request status transitions (no explicit transition matrix found in `schemas.py`/services), then CI.
- Theme/static asset cache version bumped to `20261110-1` so browsers load the fixed `theme.js`.

## Step 2 — CI (2026-11-10)

- Added `.github/workflows/ci.yml`: pytest, Ruff, `node --check` for all JS, on push to `crm-foundation`/`main` and on every PR. PySide6 is intentionally not installed (legacy desktop UI only; tests do not import it).

## Step 3 — Request status rules (stage 2, 2026-11-10)

- Audit: statuses could be set to anything via `PUT /api/requests/{id}` (request form and pipeline drag-and-drop); no transition checks. Quote selection correctly does NOT move a request to `awaiting_decision`; recording a policy sets `issued`.
- Added `validate_status_change` (services/requests.py): `issued` only when an issued/active policy exists for the request; an `issued` request can only go to `cancelled`. Other moves stay free (reopening refused/cancelled, reordering stages). Violations return HTTP 409 with a Russian message, which the pipeline board already shows.
- Tests: `tests/test_request_status_rules.py`. Full suite 194 passed, Ruff clean.
- **Open gaps (next steps):** (1) no field records that an offer was actually delivered to the client, so `awaiting_decision` cannot yet be validated (needs migration + UI); (2) no status-change history table (rule: keep history of important changes) — needs migration; (3) Task ↔ Request, snapshots and documents scenarios still to be reviewed.

## Step 4a — Request status history (2026-11-11)

- New table `request_status_history` (migration `0028_request_status_history`, append-only: from/to status, source `manual|calculation|policy`, timestamp; cascades with the request).
- All status writers (manual edit, calculation/offer progress, policy issuance) now go through `services/status_history.change_request_status`, which logs and is a no-op when unchanged. Read API: `GET /api/requests/{id}/status-history`.
- Tests: `tests/test_request_status_history.py` (incl. offline `alembic upgrade --sql` of the new revision). 199 passed, Ruff clean. `tests/test_request_calculations.py` string assertions updated for the new `session` argument (behaviour unchanged).
- **Not verified here:** applying the migration to a real PostgreSQL. Owner must run `alembic upgrade head` locally (`.venv\Scripts\python -m alembic upgrade head`). History starts from now; request creation is not logged yet; no UI for the history yet.
- Next: Step 4b — "offer delivered to client" field + validation for `awaiting_decision`.

## Step 4b — Offer handed to client (2026-11-11)

- New column `insurance_quotes.sent_to_client_at` (migration `0029_quote_sent_to_client`) = the fact that an offer was actually delivered to the client.
- `POST /api/requests/{id}/quotes/{quote_id}/sent` body `{"sent": true|false}`: records/undoes the fact. Recording moves the request to `awaiting_decision` from new/data_collection/calculation/offer_sent (history source `quote_sent`); never regresses later stages. Rejected/expired quotes cannot be sent (HTTP 409).
- Rule: a manual change to `awaiting_decision` is rejected (HTTP 409) unless some offered/selected quote has `sent_to_client_at`. Selecting a quote still does not change the request status.
- Tests: `tests/test_quote_sent_to_client.py`, updated `tests/test_request_status_rules.py`; 208 passed, Ruff clean. Migration verified only as offline SQL; owner must run `alembic upgrade head`.
- **No UI yet:** until step 4c adds a «Передано клиенту» button on the offer row, the only way to reach `awaiting_decision` is this API call.
- Note: the user's local branch `fix/russian-encoding-and-vu-label` was reviewed; everything except removing `required` from the quote insurer/premium inputs is already in `crm-foundation` (left unmerged, intent unknown).

## Step 4c — «Передано клиенту» button (2026-11-11)

- Migrations 0028 and 0029 were applied by the owner on the real PostgreSQL without errors (confirmed from his console output).
- Offer rows in the request card now have a «Передано клиенту» / «Отменить передачу» button (active offers only) and show «Передано клиенту: <date>». Uses `POST /api/requests/{id}/quotes/{quote_id}/sent`.
- After marking, the open request form's remembered status is refreshed; otherwise saving the form would write the old stage back over `awaiting_decision`.
- `request-ui.js` cache version bumped to `20261111-1`. Tests: `tests/js/render_quote_check.js` runs the real row renderer in Node; 210 passed, Ruff clean.
- **Not verified:** the full click flow in a real browser against the real server (no database available here).
- Next: Step 4d — show the status history in the request card; then stage 2 leftovers (Task ↔ Request, snapshots, documents scenarios).

## Hotfix — request form did not save (2026-11-11)

- Symptom (reported by owner): «Сохранить изменения» / «Создать заявку» did nothing.
- Cause: the hidden block «Добавить предложение» lives inside `#request-form`, and its inputs `request-quote-insurer` / `request-quote-premium` had `required`. A required empty field inside a hidden block makes the browser silently refuse to submit the form. The add-quote button already validates these fields in JS.
- Reproduced in headless Chrome (submit event never fires on `crm-foundation`, fires after the fix). Removed `required` from both inputs (same change the owner had made on his local branch, which I had wrongly left out as "intent unknown").
- Guard: `tests/test_form_submit_not_blocked.py` fails if any `required` field sits inside a hidden block of a form in `request_modal.html`.
- Lesson: the earlier claim "everything except `required` is already merged" should have been tested; unmerged differences in a user's branch are likely fixes for bugs he already saw.

## Step 4d — Status history in the request card (2026-11-11)

- Owner confirmed after the hotfix that saving requests works again.
- The request card has a collapsible «История статусов (N)» under the calculations section: date/time, `from → to`, source (вручную / расчёт / оформление полиса / передано клиенту). Loaded on open and refreshed with the calculations (so it updates after «Передано клиенту»). Empty state: «Смены статуса пока не зафиксированы.»
- Fixed literal «?» separators (corrupted text) in the policy row and in the offer dropdown of the policy form; now «·» and «₽».
- `request-ui.js` cache version `20261111-2`. Tests: `tests/test_status_history_ui.py`, `tests/js/render_status_history_check.js`; 215 passed, Ruff clean.
- **Not verified:** real browser against the real server. History only contains changes made after migration 0028 (earlier ones were not recorded).
- Next: stage 2 leftovers — Task ↔ Request scenarios, snapshots, documents; then stage 3 (dashboard).

## Step 5a — Task ↔ Request audit and idempotent follow-up tasks (2026-11-11)

- Owner confirmed the status history is visible in the card.
- Audit of tasks: the link is optional, `ON DELETE SET NULL`, validated against the client on create/update; the edit forms always send `request_id` so editing keeps the link; follow-up tasks copy `request_id`.
- **Defect found:** completing an annual task twice (double click, or confirming the "manually edited dates" dialog twice) created duplicate follow-up tasks, against the rule that repeated processing must not repeat side effects.
- **Fix:** `create_next_task_from_current` first looks for an open task with the same client, request, title and dates and returns it instead of creating another. Tests: `tests/test_task_completion_idempotency.py` (fail on the previous code); 220 passed, Ruff clean.
- Still to review in stage 2: snapshots and document-selection scenarios. Stage 7 will add automatic tasks from business events (not present today).

## Step 5b — Snapshots and documents audit; stage 2 closed (2026-11-11)

- Snapshots: versioned, append-only (only GET/POST routes, no update/delete code), and every calculation attempt stores a copy of the latest snapshot, so later client edits do not rewrite past data. Created by the request form after saving participants, vehicle and documents.
- Stale-calculation cleanup deletes only `CalculationAttempt` rows (offers go with them); no client, vehicle, request, policy or snapshot is deleted.
- Documents: the form blocks saving while documents are loading or failed to load, so a load error cannot silently wipe the saved selection; the server accepts only documents of the request's participants and chosen vehicle, and rejects duplicates.
- No defects found. Added `tests/test_stage2_guarantees.py` (5 structural guards); 225 passed, Ruff clean.
- Known minor risk (left as is, single-user app): two simultaneous snapshot creations for one request would hit the unique `(request_id, version)` constraint and return an error instead of retrying.
- Stage 2 is complete. Next: stage 3 — dashboard and work processes (task display and deadlines, filters, task→request navigation, indicators, quick actions; settings and logout are not present).

## Step 6a — Dashboard: correct day windows and task/pipeline → request navigation (2026-11-11)

- Stage 3 audit: the dashboard is task-only (counters Просрочено / На сегодня / 7 дней / Открытые; lists «Требует внимания», «На сегодня», «Следующие 7 дней»). No sales indicators yet; no settings page or logout (single-user app).
- **Defect:** the "next 7 days" window and the metric filters took dates via `Date.toISOString().slice(0,10)` (UTC). In Russian time zones this shifted the window by one day: "next 7 days" showed 6 days and included today's tasks. Fixed with a local-date helper in `index.html` and `task-ui.js`. Verified with the real `updateDashboard()` in Node under Moscow, Vladivostok, Los Angeles and UTC; the old code fails in Moscow (6 instead of 7).
- **Navigation gap:** a task could not lead to its request, and a pipeline card opened only the client. Now a task with a request shows «Заявка: …» linking to `/clients?open=<client>&request=<request>`, the pipeline card uses the same link, and `request-ui.js` opens the client first and then the request (closing returns to the client card); the URL is cleaned so a reload does not reopen it. `app.js` skips its plain client open when `request` is present.
- Versions bumped: `app.js`, `task-ui.js`, `pipeline.js` → `20261111-1`; `request-ui.js` → `20261111-3`. Tests: `tests/test_dashboard_navigation.py`, `tests/js/dashboard_dates_harness.js`; 234 passed, Ruff clean.
- **Not verified:** the deep link and pipeline click in a real browser against the real server.
- Next (6b): useful sales indicators on the dashboard (requests by stage, offers awaiting decision, policies expiring soon) from real data only.

## Step 6b — Dashboard sales indicators (2026-11-11)

- New `services/dashboard.py` (pure `build_sales_overview` + thin `get_sales_overview`) and a «Продажи в работе» section on the home page, from real data only:
  - request counts for the six active stages (links to the pipeline); closed requests (issued/refused/cancelled) are excluded;
  - «Ожидают решения клиента»: requests in `awaiting_decision`, longest waiting first, days counted from the earliest `sent_to_client_at` of an active offer (requests without that date are listed last as «дата передачи не указана»);
  - «Полисы заканчиваются в ближайшие 30 дн.»: issued/active policies ending today … +30 days, soonest first; each row links to the client and request. Lists show at most 5 rows, counts show the full number.
- The home route catches failures of this block (logged, page still opens without it).
- Tests: `tests/test_dashboard_sales.py` (aggregation rules, empty data, rendering, all 4 SQL statements compile for PostgreSQL, failure guard); 242 passed, Ruff clean. Layout checked in headless Chrome with sample data (light theme) — this caught the block being placed outside `<main>`.
- `app.css` version `20261111-1`. **Not verified:** real data on the owner's database; Gloss theme appearance; no "policy already renewed" logic (an expiring policy stays listed until it ends even if a new one was issued).
- Stage 3 remaining: settings page and logout (single-user local app: decide later); then stage 4 (integrations centre).

## Step 7a/7b — Integrations centre: design, storage, service (2026-11-12)

- Stage 3 closed (settings page and logout moved to `docs/WISHLIST.md`, new file). Design of stage 4 in `docs/INTEGRATIONS_DESIGN.md`.
- New table `integration_settings` (migration `0030_integration_settings`), model `IntegrationSetting`, `services/secrets.py` (Fernet encryption; key from `AUTO_INSURER_SECRET_KEY` or auto-created `data/secret.key`, git-ignored, mode 0600), `services/integrations.py` (provider registry, database-over-`.env` resolution, enable/disable, set/clear key, check result record; the secret is never returned). New dependency `cryptography` (also in CI).
- Nothing in the UI/API changes yet; DaData still works as before. Tests: `tests/test_integration_settings.py`; 252 passed, Ruff clean (checked on Python 3.14).
- **Owner action later:** after merge run `git pull origin crm-foundation` and `.venv\Scripts\python -m alembic upgrade head` (and `pip install -e ".[dev]"` for the new dependency).
- Next (7c): API for the integrations centre.

## Step 7c — Integrations API (2026-11-12)

- New routes: `GET /api/integrations`, `PUT /api/integrations/{provider}` (`enabled`, `secret`; empty secret keeps the stored key), `DELETE /api/integrations/{provider}/secret`, `POST /api/integrations/{provider}/check` (diagnostic, result stored; message never contains the key). Unknown provider → 404. Responses never contain a secret.
- DaData adapter and the three existing `/api/integrations/dadata/*` routes now use the effective credentials (database over `.env`); `.env` still works. Timeout 4 s, errors → 503 as before; manual entry unaffected.
- Tests: `tests/test_integrations_api.py`; 257 passed, Ruff clean. Not verified against the real DaData service (no key).
- Next (7d): Settings → Integrations page.

## Step 7d — Settings → Integrations page (2026-11-12)

- New page `/settings/integrations` (sidebar link «Интеграции» on every page): per provider an on/off switch, write-only key field, «Сохранить ключ», «Проверить», «Удалить сохранённый ключ», last check result. Key is never shown after saving; DOM built with `textContent` only. `app.css` → `20261112-1`.
- Checked in headless Chrome against the real app with a fake session: switch, save key (key not present in page), check (shows «Сервис недоступен…» because the sandbox has no DaData access), no JS errors; this caught a stale-screenshot mistake, not a defect. **Not verified:** a real DaData key, Gloss theme, mobile width.
- Tests: `tests/test_integrations_page.py`; 261 passed, Ruff clean.
- Next (7e): outage indication where DaData hints are used and a final audit of stage 4 (logs without personal data, manual entry unaffected).

## Step 7e — Outage indication and logging; stage 4 closed (2026-11-12)

- Client address field: when the suggestions service fails (HTTP error/timeout) a note «Подсказки адресов временно недоступны — введите адрес вручную.» appears; it hides on the next keystroke. An unconfigured/disabled integration stays silent (empty list), saving an address never depends on DaData. `app.js` → `20261112-1`.
- DaData adapter logs only the error class on failure — never the query (personal data) or the key. Tests: `tests/test_dadata_outage.py`; 263 passed, Ruff clean.
- **Not verified in a browser:** the outage note (needs the clients page with a database).
- Stage 4 done: unified settings page, enable/disable, encrypted keys, diagnostics, outage indication, manual entry unaffected. Not covered: retry/cache of repeated calls (no paid provider yet; revisit with stage 6).
- Next: stage 5 — DaData: audit what hints exist (address, issuing authority), add document/passport hints only where free of risk, test without key and when unavailable.

## Step 8 — DaData audit (stage 5) (2026-11-12)

- Owner confirmed DaData address hints work with a real key.
- Audit: DaData is used for (1) client addresses (`address`), (2) passport «Код подразделения» → «Кем выдан» (`fms_unit`). Both go through the server (key never reaches the browser), return an empty list without a key / when switched off, time out after 4 s, and never block manual entry. Other documents (STS, PTS, policies) have no DaData source, so no hints are added there.
- Gap fixed: the passport lookup had no outage message; it now shows «Подсказки по коду подразделения временно недоступны — заполните поле «Кем выдан» вручную.» `app.js` → `20261112-2`. Tests extended; Ruff clean.
- **Not verified:** the passport outage note in a browser; the passport lookup with a real key.
- Stage 5 closed. Next: stage 6 (insurer APIs) needs real provider contracts/credentials — preparing a provider-neutral connector layer on top of the integrations centre.

## Step 9a — Insurer connector layer (stage 6 preparation) (2026-11-12)

- Real insurer/aggregator APIs need contracts and credentials that do not exist yet, so a provider-neutral layer is built first: `services/connectors/` with the `Connector` contract (`calculate(snapshot, credentials) -> list[InsuranceQuoteCreate]`, errors as `ConnectorError(code, message)`), a registry, and an offline **demo connector** (`demo_insurer`) whose offers are invented and always labelled «(демо)» with `details_json.demo = true`.
- Integrations registry generalised: providers without a key (`needs_secret=False`) and a default on/off state; `demo_insurer` is **off by default** and appears on the Интеграции page. DaData behaviour unchanged.
- Tests: `tests/test_connectors.py`; 270 passed, Ruff clean. Nothing visible to the user yet except the new switch.
- Next (9b): runner that creates a calculation attempt, calls the connector, stores offers or the error (never blocking manual entry, no duplicate calls for the same snapshot within 15 minutes) and the API; (9c) a «Рассчитать» button in the request form.

## Step 9b — Calculation runner and API (2026-11-12)

- `services/calculation_runner.py`: `run_connector_calculation` creates an attempt from the latest saved snapshot, calls the connector, stores offers (status moves through the existing rules) — or saves the attempt as `failed` with a readable message. Connector errors and unexpected bugs never reach the caller (only the error class is logged, no snapshot/keys). The same snapshot is not sent to the same provider twice within 15 minutes: the earlier completed result is returned with `reused: true`.
- API: `GET /api/connectors` (code, title, type, available), `POST /api/requests/{id}/calculations/run` `{provider_code}` → `{attempt, quotes, reused}`; unknown connector 404, switched off 409, no saved snapshot 409, unknown request 404. Manual attempts/offers are untouched.
- Tests: `tests/test_calculation_runner.py` (fake session; real SQL compiled for PostgreSQL); 279 passed, Ruff clean. **Not verified against a database or browser.**
- Next (9c): «Рассчитать (демо)» button in the request form showing the result.

## Step 9c — «Рассчитать» button in the request form (2026-11-12)

- The request form loads `/api/connectors` (failure → no buttons) and shows «Рассчитать: <источник>» for every available connector next to the manual «+ Новая попытка расчёта». The result appears in the attempt/offer lists; a failed attempt shows its reason both in the list and in a message («Предложения можно внести вручную»); a reused result says so. Texts are escaped. `request-ui.js` → `20261112-1`.
- To try it: Интеграции → switch on «Демо-страховая» → open a saved request → «Рассчитать: Демо-страховая». Offers are invented and labelled «(демо)».
- Tests: `tests/test_connector_ui.py` (structural); 283 passed, Ruff clean. **Not verified in a real browser** (needs the database).
- Stage 6 status: platform ready; real insurers/aggregators are blocked on contracts and credentials from the owner.

## Step 10a — Stage 7 audit and an encoding defect (2026-11-12)

- Audit: no task is created from events today (see `docs/AUTOMATION_PLAN.md` for the plan and rules).
- Defect found: six validation messages (policy creation: wrong client/vehicle/offer, missing insurer or number, end before start, non-RUB currency) had been stored as `????` in the source, so users would have seen question marks. Restored in Russian; guard `tests/test_no_corrupted_text.py` now fails on any run of 4+ question marks in source files. 284 passed, Ruff clean.

## Step 10b — Automatic renewal task (2026-11-12)

- Recording a policy with status issued/active now creates one open task «Продление полиса <страховая> №<номер>» (type `renewal`, linked to client and request): due 30 days before the policy end date, starting 14 days earlier, never in the past; no task for ended or cancelled policies; repeating the event never creates a second open task with the same title. The task creation runs in a savepoint: if it fails, the policy is still saved (error class logged only). Code: `services/automation.py`.
- Test fake sessions cover dates, idempotency, containment; 291 passed, Ruff clean. **Not verified on a real database/browser.**
- Existing policies are not back-filled (only new ones). The renewal task is not linked to a specific policy row; deduplication is by title.
- Next (10c): «Узнать решение клиента» task when an offer is marked as sent to the client.

## Step 10c — Automatic follow-up task (2026-11-12)

- The first time an offer is marked «Передано клиенту», one open task «Узнать решение клиента» (type `follow_up`, linked to client and request) is created, due in two days. Repeating the button or undoing does not create more; if the previous such task is still open, none is added. Failure of the automation never blocks the offer update (savepoint, error class logged).
- Tests: `tests/test_quote_sent_to_client.py`, `tests/test_auto_renewal_task.py`; 294 passed, Ruff clean. **Not verified in a real browser/database.**
- Stage 7 status: renewal and follow-up tasks automated; background jobs, per-automation switches and analytics remain (see `docs/AUTOMATION_PLAN.md`, `docs/WISHLIST.md`).

## Step 11 — Policy form: number after payment, autofill from the offer (2026-11-13)

Owner feedback: the number is usually unknown until payment, yet the form demanded it, and picking an offer did not fill anything.
- **Rule now:** the policy number is optional for an unpaid policy; it is required for partial/paid/refunded. A policy without a number shows «номер не указан» (list and dashboard). Migration `0031_policy_number_optional` makes the column nullable (several unnumbered policies are allowed; numbered ones stay unique per insurer).
- **Add the number later:** new `PUT /api/requests/{id}/policies/{policy_id}` (number, payment status, policy status, notes) and an «Изменить» button on each policy; in edit mode only these fields are editable. Duplicate number → readable 400; «paid» without a number is refused.
- **Autofill:** choosing an offer fills insurer, product and premium; the offer marked as selected is preselected; only active offers (offered/selected) are listed, with Russian status names.
- Renewal task title no longer contains the number (`Продление полиса <страховая> до <дата>`), so adding the number later cannot create a duplicate task.
- Side effect fixed: policy API missing import was caught by Ruff before merge. Tests: `tests/test_policy_number_optional.py`; 308 passed, Ruff clean. **Not verified in a real browser/database** (form behaviour is covered by structural tests only).
- **Owner action:** `git pull origin crm-foundation`, `.venv\Scripts\python -m alembic upgrade head`, restart, Ctrl+F5.

## Step 12 — Handoff specification and docs refresh (2026-11-13)

- New `docs/AGENT_HANDOFF.md`: self-contained specification for any agent/developer to continue the project (owner profile and autonomy rules, batched work, environment and process, security limits, business rules, test techniques, roadmap status, next steps, known gaps, definition of done).
- README: sections for issued policies, integrations centre, connectors, automatic tasks, pointer for other agents, reminder to reinstall dependencies. `docs/DEVELOPMENT_CONTEXT.md` header now points to the handoff file; `docs/WISHLIST.md` got a «Waiting for the owner» section.
- Working agreement from the owner: small usage limit → work in batches of several steps, one report per batch.

## Steps 13–15 (batch) — AI foundation, client message, automation switches (2026-11-13)

- **13 (AI foundation):** `docs/LLM_DESIGN.md` (nothing leaves the PC unless switched on; anonymised; preview; drafts only); `services/anonymizer.py` — reversible replacement of known values (name incl. parts, phone, e-mail, passport, address, VIN, plate) and stray patterns; tests in `tests/test_anonymizer.py`. No external model connected.
- **14 (client message):** «Сообщение клиенту» button in the request form (shown when active offers exist) → `GET /api/requests/{id}/client-message` → read-only text + «Скопировать». Local template, cheapest offer first, period and validity included. `request-ui.js` → `20261113-2`. Tests: `tests/test_client_message.py`.
- **15 (switches):** automatic tasks are now providers `auto_renewal_task` / `auto_follow_up_task` (on by default, no key) with switches on `/settings/integrations`; key field hidden for key-less items. Checked in headless Chrome (4 cards, 1 key field, switch works, no JS errors). `integrations.js` → `20261113-1`.
- 322 passed, Ruff clean. **Not verified:** the message button against a real database/browser; copy-to-clipboard in the owner's browser.

## Steps 16–19 (batch) — Browser assistant, СекретарЪ-like (2026-11-13)

Owner's key reference: https://секретарь.рф (extension that fills insurer cabinets and compares prices).
- **16 design:** `docs/BROWSER_ASSISTANT_DESIGN.md` (flow, safety rules, adapter contract, honest limits).
- **17 server side:** pairing code (provider `browser_extension`, generated, encrypted, shown once, new code invalidates the old), `GET /api/extension/ping|requests|requests/{id}/job`, `POST /api/extension/requests/{id}/results` — all behind `X-Extension-Token`; results become a calculation attempt with offers or a failed attempt. Integrations page: «Создать код сопряжения». Tests: `tests/test_browser_extension_api.py`.
- **18 extension:** `extension/` (MV3): background worker (only CRM client), popup (pairing, request list, site choice, «Рассчитать»), content script + adapter registry, demo adapter + local practice page, «снять структуру страницы» (field list without values). Tests: `tests/test_extension_package.py`; CI now runs `node --check` on extension files.
- **19 end-to-end:** `tests/e2e/test_extension_flow.py` loads the real extension in real Chromium: lists requests, opens the practice page, fills it, reads two prices, delivers them to the CRM API; plus the structure tool test. Local only (skipped without Playwright).
- 342 tests (+2 e2e), Ruff clean. **Not verified:** any real insurer site (none yet), the owner's Chrome/Yandex, the CRM against a real database for the new routes.
- **Owner actions:** `git pull origin crm-foundation`, restart the app, Ctrl+F5; install the extension (`extension/README.md`); send the names of 2–3 most used sites.

- Owner clarification (2026-11-13): the project folder on the owner PC is `D:\AutoInsurer\auto-insurer` (one level deeper than assumed); instructions now say «папка с pyproject.toml».

## Step 20 — Pampadu adapter (2026-11-13)

- `extension/adapters/pampadu.js`: `pampaduBuildPlan` (pure CRM snapshot → form values) and `pampaduFillForm` (DOM; label-based search, Vuetify drop-downs, person blocks holder → owner → drivers, toggles «Он же собственник/водитель», «Мультидрайв»). Fill-only (`collectsResults: false`): never presses «Проверить»/«Рассчитать»; yellow banner lists unfilled fields. Not filled: engine power, term, previous policy.
- `content.js` finds the adapter by `origin`, waits up to 300 s for the form URL (login/SPA); `background.js` has `clearJob`; popup error now shows the CRM address. `recon.js` redacts labels that look like personal data (found in the owner's first dump: name/e-mail/id in a button label — not copied anywhere).
- Tests: `tests/test_pampadu_plan.py` (Node, real JS), `tests/e2e/test_pampadu_fill.py` (real Chromium on `extension/dev/fake-pampadu.html`), package tests. 351 passed, Ruff clean. The practice form is *my model* of the real one: **not verified on the live site**.

## Step 21 — Renewed policies and back-fill (2026-11-13)

- Dashboard: `is_renewed` hides an expiring policy when the same client has a later policy for the same vehicle (or the same product when neither has a vehicle). Conservative: another car never hides it.
- `backfill_renewal_tasks` + `POST /api/automation/renewal-backfill` (409 when the switch is off) + button on the Интеграции page (`integrations.js` → `20261113-3`). Skips policies whose renewal task existed in any status.
- 356 passed, Ruff clean. **Not verified:** in the owner's browser/database.

## Step 22 — Offers to Excel (2026-11-13)

- `services/offers_export.py`, `GET /api/requests/{id}/offers.csv`, button «Скачать в Excel» in the offers block; `request-ui.js` → `20261113-3` (pinned in templates and `tests/test_request_snapshots.py`). Tests: `tests/test_offers_export.py`. 360 passed, Ruff clean. **Not verified:** opening the file in the owner's Excel.

## Step 23 — Dark theme polish (2026-11-14)

- First run on a real local PostgreSQL 16 (migrations 0001–0031, data seeded through the API): dashboard, clients, pipeline and integrations pages screenshotted in the dark theme at 1280 px and 390 px.
- Fixed: white search fields and drop-downs on pages (now dark glass with light text; dialogs keep their pinned light fields); light «Задач: N» badge; underlined text on link-style buttons; flat stage cards on the dashboard; **horizontal page scroll on the pipeline page in every theme** (hidden `sr-only` labels inside the board were positioned against the page, not the board).
- `app.css` → `20261114-1`. Guard test in `tests/test_theme_preferences.py`. 361 passed, Ruff clean.

## Step 24 — Sticky sidebar and fork brief (2026-11-14)

- Owner report: on tall pages the «Оформление» button sank to the bottom of the page. The sidebar is now sticky (`position: sticky; height: 100vh`) above 900 px; checked in Chromium on tall pages (button inside the viewport after scrolling).
- Added `docs/FORK_BRIEF.md` — brief for an agent working in a fork.

## Step 25 — Russian labels in the client list (2026-11-14)

- Client type and communication channels in the client table are shown in Russian (Физическое/Юридическое лицо; Телефон, E-mail, Telegram, WhatsApp, MAX, Viber, VK); unknown values are shown as is. Checked on a real local PostgreSQL. Test: `tests/test_ui_labels_russian.py`. 363 passed, Ruff clean.

## Step 26 — Dark dialogs (2026-11-14)

- Dialog forms in the dark theme: dark glass fields with light text, dark participant blocks (inline styles from `request-ui.js` overridden), disabled fields dimmed, `color-scheme: dark` for date pickers. Scanned the request, task, client and new-client dialogs and the policies page for light backgrounds: none left. `app.css` → `20261114-2`. 364 passed.
- Owner direction: forget Pampadu, target НЭП (el-polis.ru); recorded in WISHLIST and FORK_BRIEF.

## Step 27 — НЭП adapter (2026-11-14)

- Owner sent a structure dump of https://el-polis.ru/agent (OSAGO form): clean, no personal data, stable field ids (`Mark`, `Insurer__FIO`, `FullDriversInfo__N__…`, …); many fields exist twice (desktop + phone copies), so the adapter uses the visible copy.
- `extension/adapters/elpolis.js`: `elpolisBuildPlan` (pure) + `elpolisFillForm`; fill-only; never presses «Рассчитать», «Сохранить черновик», «Очистить», «Найти», «Автозаполнение полей», «Проверить КБМ». Unfilled items (engine power, purposes other than Личная/Такси, anything missing) go to a banner. Pampadu is parked (`defaultSelected: false`).
- Content script entry for `https://el-polis.ru/*`; popup honours `defaultSelected`.
- Tests: `tests/test_elpolis_plan.py` (Node, real JS), `tests/e2e/test_elpolis_fill.py` (Chromium, practice form `extension/dev/fake-elpolis.html`), package tests. All green. **Not verified on the live site**: drop-down option selectors, DaData suggestion on the FIO field, input masks (phone, dates), the meaning of `insurer_is_ownered2`.

## Step 28 — Dark dialogs: the surfaces step 26 missed (2026-11-14)

Checked every dialog in a real Chromium against an isolated PostgreSQL schema with invented data, then
scanned the rendered DOM for light surfaces and for text below WCAG AA (4.5:1). Step 26 left four defects:

- **Task dialog: white text on a light card.** `task-ui.js` paints `.task-detail-field` (`#f7f9fc`) and
  `.task-detail-value` (`#f4f7ff`) light; step 26 turned their text light (`#edf2ff`), so values were
  almost invisible (~1.05:1). Both surfaces are now dark glass.
- **Task dialog: «Удалить» button** had no background, so the browser's default grey fill showed through:
  `#b42318` text on grey, 1.2:1. Now a dark red glass button, 10.5:1.
- **Request dialog:** the vehicle and document choice cards (`#fff`, from `request-ui.js`) stayed white;
  the request status/calculation summaries and vehicle hints were dark grey on dark glass (2.2–4.2:1).
- **«Оформление» panel:** it is not a `.modal`, so the step-26 rule never reached it and its selects kept
  the light palette. They are dark now; `-webkit-text-fill-color` is set together with `color`, otherwise
  the old fill colour still paints the text.
- Also: native `select` dropdown lists are dark everywhere (not only inside dialogs); the «Задачи клиента»
  list hover no longer flashes white.
- `app.css` version in all four templates was still `?v=20261114-1` while step 26 claimed `-2`; now bumped to
  `20261114-2`, so browsers pick the new file up. New guard tests read the «Dark dialogs (gloss)» section and
  the template versions.

Verified in Chromium (Gloss and Standard, 1280 and 390 px): new client, client card, request (top and
bottom), policy form, task detail, task create, «Оформление». Zero light surfaces and zero text below 4.5:1
inside the dialogs; no horizontal page scroll (0 px) on every screenshot. Local run on this PC: 371 passed;
two tests that need the environment (port 8765 already used by the running app, cp1251 subprocess output)
fail here only and are green in CI. Ruff clean.

## Step 29 — Whole portfolio to Excel (2026-11-14, fork branch `feature/portfolio-excel`)

- New button «Скачать портфель» on `/clients` and endpoint `GET /api/export/portfolio.zip`: one archive with
  `clients.csv`, `policies.csv`, `requests.csv` and `README.txt`. Excel opens each CSV directly (UTF-8 BOM,
  «;», Russian decimal comma), same convention as `offers.csv`.
- Columns: clients — type, birth date, primary phone/e-mail, passport series+number, issued by, department
  code, comment, created; policies — client, insurer, product, number, status, payment, premium, issue and
  validity dates, vehicle (make/model/year/plate), notes; requests — client, title, insurance type, status,
  channel, dates, created. Internal codes are translated to Russian (`services/portfolio_export.py`).
- Formula-injection guard: a cell starting with `=`, `@`, tab or a sign that is not a phone/number gets a
  leading apostrophe; `+79123456789` stays untouched.
- Data is queried only through `build_portfolio_zip(session)`; the CSV builders are pure and tested without a
  database (`tests/test_portfolio_export.py`, 8 tests, fake session keyed by model).
- `app.css` → `20261114-3` (new `.topbar-actions` rule); the version guard now requires the same version on
  all four pages instead of a literal string.

Verified end to end on a real PostgreSQL schema with invented data: the archive downloads (HTTP 200,
`application/zip`, 1546 bytes), contains four members; the phone is written as `+79123456789`;
`policies.csv` has «8450,50» and «Toyota Camry, 2018 · А123ВС77»; `requests.csv` has «ОСАГО»/«Выпущено»/«Telegram».
Chromium at 1280 and 390 px in both themes: the button is visible and the page has 0 px horizontal overflow.
Full local run: 379 passed, 2 environment-only failures (same two as above), Ruff clean.
**Not tested by the owner in Excel yet.**

## Step 30 — Client list: удобно и красиво (2026-11-14, fork branch `feature/clients-polish`)

Audited every page in Chromium (both themes, 1280 and 390 px) against a seeded schema, then fixed what the
screenshot showed to be wrong or noisy, not just what looked plain:

- **Legal entities had no name.** The name cell printed only last/first/middle name, so an organization row
  showed «Юридическое лицо» and an empty title. Now `organization_name` is used as a fallback (search too).
- **Dead buttons.** Every row/card had three disabled placeholders («Полисы», «История», «Документы») next to
  three working actions. Removed; the card layout grid went from 6 to 3 columns.
- **Clickable name.** The name is now a button that opens the client card (double-click on the row still
  works); hover shows the accent colour and an underline.
- **Contacts fallback.** Phone/e-mail columns only showed contacts with `purpose = insurance`, so a client
  with a communication contact looked empty. The insurance contact still wins, otherwise any contact is used.
- **Card layout on a phone.** The table's `min-width` made cards 760 px wide inside a 390 px screen (cut off,
  three buttons half-visible). Cards now fit the screen, open by default below 700 px, and hide empty
  fields (birth date, phone, e-mail, channels) instead of printing «—».
- **Task badge** moved to the meta line under the name (it used to wrap under the name and stretch the row).
- **Keyboard:** «/» focuses the client search, Escape clears it. Two asset versions bumped
  (`app.css`, `theme.js`, `app.js`, `task-ui.js` → `20261114-4`).

Verified in Chromium: organization name visible, 4 rows × 3 actions, no disabled buttons, name opens the
card, «/» focuses and filters to one row, Escape restores all rows, cards view keeps 3 actions, phone width
defaults to cards, 0 px page overflow on every screenshot. Tests: `tests/test_client_list_usability.py`,
extended `tests/test_client_cards_view.py` (narrow-screen default through the real `theme.js`). Full local
run: 386 passed, 2 environment-only failures, Ruff and `node --check` clean.
**Not shown to the owner yet.**

## Step 31 — Dashboard: no more hole in the task area (2026-11-14, fork branch `feature/dashboard-balance`)

- «На сегодня» and «Следующие 7 дней» now share one right-hand column (`.dashboard-column-stack`), and the
  column cards align to the top instead of stretching to the tallest sibling. Before, the third card sat under
  «Требует внимания» and left a large empty block on the right.
- Checked in Chromium at 1280 and 390 px: no page overflow; screenshots of the dashboard in the Gloss theme.


## Step 32 — Autonomy: full backup and one-click start (2026-11-17, fork branch `feature/backup-and-start`)

The fork is now an independent project (see `docs/FORK_NOTES.md`), so it must be usable without the original
line and without a programmer nearby.

- **Backup.** `GET /api/backup.json` returns every table (21) as one JSON file, downloaded as
  `backup-YYYY-MM-DD.json`; the dashboard has a «Резервная копия» button. Values are JSON-friendly without
  losing precision: dates ISO, `Decimal` as text, UUID as string; JSONB columns are kept as is. The builder is
  `services/backup.py` (`build_backup`), tested without a database (`tests/test_backup.py`, 5 tests: every
  table present, date/UUID/Decimal serialisation, readable UTF-8 JSON, file name). Restoring came in step 34.
- **Start.** `start-crm.cmd` starts a stopped `postgresql*` service, checks `.venv`, runs the app on port 8898
  and opens the browser (`auto_insurer.main`). The owner's original copy stays on 8765, so both can run.
- Verified on a real PostgreSQL schema: POST a client → `GET /api/backup.json` returns 200,
  `application/json; charset=utf-8`, `attachment; filename="backup-2026-11-17.json"`, 21 tables, one client row
  with `birth_date` `1980-01-02` and a timezone-aware `created_at`. The dashboard button is visible at 1280 and
  390 px, no page overflow. Full local run: 392 passed, 1 environment-only failure (the cp1251 offline-migration
  test), Ruff clean.

## Step 33 — GitHub Actions restored (2026-11-17)

The owner granted the GitHub CLI token the `workflow` scope, so `.github/workflows/ci.yml` is back in the
repository (this time it runs on pushes to `fork-main` and on any pull request, plus manual dispatch). The
file had been removed only because GitHub rejected pushes containing it without that scope.

First run on `fork-main`: **success**, 385 passed, 4 skipped (the Playwright end-to-end tests skip because CI
does not install browsers, as before), Ruff and `node --check` clean. Local runs still use the same commands;
the two Windows-only failures never appear in CI.

## Step 34 — Restore from a backup (2026-11-17, fork branch `feature/backup-restore`)

The backup from step 32 was write-only; now it can be restored, which also makes it a way to move the CRM to
another computer.

- **New page «Данные»** (`/settings/data`, linked in the sidebar of every page): download a copy, choose a
  file, «Проверить» → a table with what is inside (clients, requests, policies, …) and a warning that the
  current data will be replaced, then «Восстановить данные» behind a confirmation dialog.
- **Preview first, then act:** `POST /api/backup/preview` validates the file (format, version, unknown tables,
  broken rows) and returns incoming/current counts; it changes nothing. `POST /api/backup/restore` requires
  `confirm: true`, writes a safety copy to `data/backups/backup-before-restore-<timestamp>.json`, then replaces
  all tables in **one transaction** in dependency order (`Base.metadata.sorted_tables`), rolling back on any
  error.
- Values are converted back to their column types (UUID, date, timestamp, money, JSONB), so a restore does not
  depend on implicit casts.
- Tests: 9 in `tests/test_backup.py` (validation errors, preview counts and warnings, type conversion) and 5 in
  `tests/test_data_page.py` (page renders, every page links to it, no `innerHTML`, confirmation required, API
  refuses an unconfirmed restore).

Verified end to end on a real PostgreSQL schema: 2 clients + policies + quotes + tasks → backup file (21 tables,
21.9 KB) → added a third client → restored through the page (file picker, «Проверить», confirm) → back to 2
clients, all 14 non-empty tables identical, safety copy `backup-before-restore-20261117-160543.json` written.
Full local run: 401 passed, 1 environment-only failure (cp1251 offline migration), Ruff and `node --check`
clean.

## Step 35 — Launcher: no more errors from foreign services (2026-11-17, fork branch `fix/launcher-services`)

Owner report: `start-crm.cmd` printed a red PowerShell error at startup —
`Start-Service : Service 'PostgreSQL_For_Odoo ...' cannot be started ... Cannot open ... service`.

- Cause: the script started **every** service matching `postgresql*`, including a foreign `PostgreSQL_For_Odoo`
  that this user cannot start. The error was harmless but looked like a failure.
- Now the script first checks whether the database actually answers on `127.0.0.1:5432`
  (`Get-NetTCPConnection -State Listen`). If it does, nothing is started at all. If not, it tries only services
  whose name starts with `postgresql-x64` (the real PostgreSQL installs), each inside `try/catch`, with
  `-ErrorAction SilentlyContinue` and stderr swallowed (`2>nul`). If the database still does not answer, the
  batch prints a short Russian hint and stops instead of starting a broken app.
- Second, hidden defect: the file had LF line endings. `cmd.exe` reads batch files line by line; a long line
  with LF-only endings was cut into pieces (`'not' is not recognized...`). The file is now CRLF and a new
  `.gitattributes` pins `*.cmd`/`*.bat` to `eol=crlf` so a checkout on any machine restores the right endings.
- Verified by running both branches of the real script: with the database up it reaches the app start with no
  output; with a bogus port it prints «PostgreSQL не отвечает на порту 5433…» and exits with code 1, no red
  PowerShell text.

## Step 36 — «Выход»: close the CRM from the interface (2026-11-17, fork branch `feature/graceful-exit`)

The owner asked for an exit button instead of Ctrl+C in the console, with no lost work and no processes left
behind.

- `main.py` now builds `uvicorn.Server` explicitly, stores it (and a random `shutdown_token`) on
  `app.state`, and runs it. `POST /api/system/shutdown` (header `X-CRM-Token`) sets `server.should_exit`, so
  uvicorn performs its normal graceful shutdown: in-flight requests finish (max 3 s), the lifespan cancels the
  hourly stale-calculation task, the port closes, the process exits and the `start-crm.cmd` console closes.
- The token is rendered into every page as `<meta name="crm-shutdown-token">`; without it the endpoint answers
  403, so a random website cannot stop the CRM from the browser. In development (`uvicorn auto_insurer.api:app`)
  there is no server handle and the endpoint answers 503 with a clear Russian message.
- «Выход» sits in the sidebar footer under «Оформление». It asks first; if a dialog is open the question warns
  about unsaved data. With a dialog open, closing the tab also triggers the browser's “leave page?” prompt
  (`beforeunload`). After the server answers, the page becomes «CRM закрыта. Все данные сохранены. Это окно
  можно закрыть.»
- Tests: `tests/test_shutdown.py` (5 tests: control and token on all five pages, the script sends the token and
  asks first, endpoint 503 without a server, 403 with a wrong/missing token, 200 and `should_exit` with the
  right one, token rendered from `app.state`).

Verified in a real browser against a real server started through `python -m auto_insurer.main`: click «Выход»
with the theme panel open → warning mentions unsaved data → confirm → «CRM закрыта»; the server stopped in
~3.4 s, port 8899 closed, no `python` process left. Asset versions bumped (`app.css` → `20261117-2`, new
`shutdown.js`). Full local run: 406 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 37 — Client card as a workspace: policies and history (2026-11-17, fork branch `feature/client-workspace`)

The client card showed the form, addresses, passport, documents, driver licences and contacts — but not the
client's policies or what happened to their requests. Those had to be hunted down through the pipeline.

- **API:** `GET /api/clients/{id}/policies` (every policy of the client, newest expiry first, with the vehicle
  name and `days_left` computed server-side) and `GET /api/clients/{id}/history` (last status moves across the
  client's requests, with the request title). Both 404 for an unknown client. Source:
  `services/client_card.py`; schemas `ClientPolicyRead`, `ClientHistoryEntryRead`.
- **Card:** two new blocks after «Документы клиента»: «Полисы клиента» (insurer · product, status pill, number,
  dates, vehicle, price, payment pill, «осталось N дн.», «Открыть заявку») and «История» (date, request link,
  «статус → статус», how it happened). Empty states explain when something will appear.
- **Live update:** recording or editing a policy in the request dialog dispatches `request-policies-changed`, so
  the card refreshes without reopening.
- **Bug fixed on the way:** opening a card from a URL (`/clients?open=<id>`) threw «Cannot access
  'addressList' before initialization» because `openClient` ran before the rest of `app.js` was initialised, so
  the card never opened (it only worked together with `&request=`). The auto-open now waits for the `load`
  event and calls the wrapped `window.openClient`, so documents, policies and history load too.
- Tests: `tests/test_client_card_workspace.py` (7: policy list with vehicle and days left, unknown client, history
  mapping, API 404/200, card markup and script safety). Asset versions bumped (`app.css` → `20261117-3`,
  `app.js`, `request-ui.js` → `20261117-3`; new `client-workspace.js`).

Verified in Chromium against a real PostgreSQL schema: the API returned 1 policy and 3 history entries; the card
showed «Росгосстрах · ОСАГО / Выдан / № XXX 0123456789 / 01.12.2026 → 30.11.2027 / Toyota Camry А123ВС77 /
8 450,50 ₽ / Не оплачен / осталось 378 дн.», and the history showed «Предложено → Выпущено», «Расчёт →
Предложено», «Новая → Расчёт». «Открыть заявку» opens the request dialog. Desktop 1280 and phone 390 px: no
page overflow. Full local run: 413 passed, 1 environment-only failure (cp1251 offline migration), Ruff clean.

## Step 38 — Search across clients, requests and policies (2026-11-17, fork branch `feature/global-search`)

The owner checked the dashboard search and was right: it already matches client names, phones, VIN and plates
(substring, any characters). What it did **not** find — verified on seeded data — was a policy by its number,
a request by its title, an insurer, an e-mail or a passport number: all returned zero results, because the
query only joined clients, contacts, links and vehicles.

- **New** `GET /api/search?q=` returns one list of typed results: `client`, `request`, `policy`. Clients reuse
  the existing `search_clients` (name/phone/VIN/plate), requests match `requests.title`, policies match
  `policy_number` (with or without spaces) and `insurer_name`. Every result carries a ready `url`:
  a client card, or the request dialog for a request/policy. The old client-only endpoint stays.
- **Dashboard UI:** results are grouped under «Клиенты / Заявки / Полисы»; **Ctrl+K** focuses the field,
  ↑/↓ move through results, Enter opens the highlighted one (or the first), Esc clears. Rendered with DOM
  nodes, not `innerHTML`.
- Tests: `tests/test_search.py` (6: the three kinds and their links, too-short query, which field matched,
  limit, API shape and 422, dashboard wiring and keyboard support).

Verified against seeded PostgreSQL data:

```text
'Иванов'          -> client + request
'7912'            -> client (Телефон)
'XTA2109'         -> client (VIN)
'А123ВС'          -> client (ГРЗ)
'XXX 0123456789'  -> policy (Номер полиса)
'0123456789'      -> policy (Номер полиса, spaces optional)
'ОСАГО'           -> request
'Росгосстрах'     -> policy (Страховая)
```

In Chromium: Ctrl+K focuses the box, a policy number shows the «Полисы» group with «№ … — Иванов Иван
Петрович», ↓ highlights it and Enter opens the request dialog. Full local run: 419 passed, 1 environment-only
failure, Ruff and `node --check` clean.

**Follow-up (same day):** the owner asked to close the last gap — e-mail and passport. `search_clients` now
joins e-mail contacts through an aliased `client_contacts` and compares a space-free `passport_series` +
`passport_number`, labelling matches «E-mail» and «Паспорт». Queries `ivanov@example.ru`, `4512 345678` and
`4512345678` all return the client. Three tests added (labels, both passport spellings, the SQL joins and
columns); full local run 422 passed.

## Step 39 — Client cards become real cards (2026-11-17, fork branch `feature/client-cards`)

The «Карточки» layout was the same table row, only restyled: one card per line, three fields and three
buttons. It answered "who is this" but not "what is going on with them".

- **Card grid:** cards now flow two per row on a desktop (auto-fill from 340 px), one per row on a phone.
  The inner layout switched from three columns to two, so fields do not squeeze.
- **Numbers on the card:** a chip row shows «1 полис · до 30.11.2027» (the chip turns red when the nearest
  policy ends within 30 days) and «N заявок в работе»; «Полисов нет» is shown quietly when there are none.
  The table layout hides the chips.
- **API:** `GET /api/clients/stats` — one aggregate query set (active policies with the nearest end date,
  requests not in a terminal status, open tasks) per client, source `services/client_stats.py`.
- **JS:** `client-cards.js` fetches the stats once and appends the chips to each card's first cell; it does not
  touch the table view. Rendered with DOM nodes, not `innerHTML`.
- Tests: `tests/test_client_cards_stats.py` (4: merging policies/requests/tasks, clients with no rows, API shape,
  script/CSS wiring).

Verified against seeded PostgreSQL data: `GET /api/clients/stats` returned «1 policy until 2027-11-30, 2 tasks»
for Иванов and «1 open request» for two other clients; at 1280 px the grid rendered two 478 px columns, at
390 px one 348 px column, both with 0 px page overflow. Full local run: 426 passed, 1 environment-only
failure, Ruff and `node --check` clean.

## Step 40 — Analytics page (2026-11-17, fork branch `feature/analytics`)

The owner asked for cards, then analytics, then scans. This is the analytics step.

- **New page `/analytics`** in the sidebar of every page: four numbers (active policies, premium for 12
  months, average premium, open requests with conversion), a month-by-month premium chart, tables «По
  страховым» and «По продуктам» (policies, premium, share bar) and «Продления» for 30/60/90 days.
- **Server-rendered**, no chart library and no external scripts: `services/analytics.py` returns numbers and
  ready-formatted Russian money strings; the template draws CSS bars with heights relative to the best month.
- The page is a card grid with `min-width: 0` everywhere, tables and the chart scroll inside their own
  containers, so the page never widens on a phone.
- Tests: `tests/test_analytics.py` (6: money formatting, totals/month heights/shares/conversion/renewals,
  zero premium, page renders through a stubbed service, every page links to analytics, no external scripts).

Verified on a real PostgreSQL schema: the page rendered «Действующих полисов 1», «Премий за 12 месяцев
8 450,50 ₽», «Средняя премия 8 450,50 ₽», «Заявок в работе · конверсия 2 · 33%», the insurer/product rows and
renewal counters. Chromium at 1280 and 390 px: no page overflow (fixed an initial 420 px overflow caused by the
analytics table forcing the grid wider; tables and the chart now scroll inside their cards). Full local run:
432 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 41 — Scans of client documents (2026-11-17, fork branch `feature/document-scans`)

Document rows held metadata only; the owner asked for scans (the last item of «Сканы» in his plan).

- **Storage:** a scan is one file per client document. Bytes go to `data/documents/<uuid>.<ext>` (git-ignored,
  random name so the original name never reaches the filesystem), metadata to a new `client_document_files`
  table (migration `0032_client_document_files`, FK to `client_documents` with `ON DELETE CASCADE`).
- **Limits:** PDF, JPG, PNG, WEBP up to 20 MB; anything else is rejected with a Russian message. Empty files are
  rejected. Nothing about the content is written to logs.
- **API (no new Python dependency):** raw body upload with an `X-File-Name` header (percent-decoded),
  `GET …/file` served as an attachment with `nosniff`, `DELETE …/file`. The document list now includes the file
  metadata (eager-loaded, otherwise Pydantic saw `null` after the session closed).
- **UI:** in the client card each document gets «Приложить скан» or, when a file exists, the original name,
  size and «Скачать скан / Заменить / Удалить скан» (deletion asks first). The scan control accepts a
  replacement and refreshes the list.
- Tests: `tests/test_document_files.py` (7: random-name write, type/size/empty rejection, replacement removes
  the old file, download headers, API upload/404, UI wiring).

Verified against a real schema (fresh migration applied, offline SQL renders): a PDF uploaded through the API
(201, original name «СТС.pdf»), downloaded byte-for-byte, listed with `file` metadata, `.exe` rejected (400),
and through the browser: «Приложить скан» → file picker → «Скачать скан» with «scan-test.pdf · 68 Б» →
download equal to the original → «Удалить скан» with confirmation → the attach button returns. Full local run:
439 passed, 1 environment-only failure, Ruff and `node --check` clean.

Known limitation: deleting a whole client removes the database rows (cascade) but leaves its scan files on disk;
an orphan cleanup can be added later.

## Step 42 — Commission (КВ) in policies and analytics (2026-11-17, fork branch `feature/commission`)

The owner asked to add КВ — the agent's earnings — to analytics. That starts with the policy itself.

- **Data:** `issued_policies.commission_amount NUMERIC(12,2)`, nullable (migration `0033_policy_commission`), so
  old policies stay valid and the field can be filled in later. Negative values are rejected.
- **Policy form:** a new «КВ, ₽» field next to «Сумма, ₽»; it is editable later through the same «Изменить»
  form (the update endpoint accepts `commission_amount`). The policy list in the request shows «КВ: … ₽», and
  the client card's policy block shows «КВ … ₽» beside the premium.
- **Analytics:** two new numbers — «КВ за 12 месяцев» and «Средний % КВ» (commission of policies that have it,
  divided by their premium) — plus a «КВ, ₽» column in both breakdown tables. The two breakdown tables are now
  stacked full width, so six columns fit without clipping.
- Tests: 4 in `tests/test_policy_commission.py` (schema accepts/rejects, client-card mapping, form wiring) and
  the analytics tests extended for commission totals, rate and per-insurer/product commission.

Verified on a real schema: a policy created with premium 12 500 and commission 2 500 made analytics show
«КВ за 12 месяцев 2 500,00 ₽», «Средний % КВ 20%», and «КВ, ₽ 2 500,00» in both tables; an update set the
commission on an existing policy (200, 1690.10) and the client card rendered «КВ 1 690,10 ₽»; the policy form
shows the «КВ, ₽» input. At 1280 and 390 px the page has no horizontal overflow. Full local run: 443 passed,
1 environment-only failure, Ruff and `node --check` clean.

## Step 43 — Hand-off for a new session (2026-11-17)

The owner plans to continue in a fresh chat. Added docs/SESSION_START.md (where the project lives, what to
read, current state, the next task, how to verify) and put «Current state», «Known limitations» and «Next tasks,
in the owner's order» into docs/FORK_NOTES.md. docs/FORK_BRIEF.md now points to them, because the fork is
independent and no longer follows the original brief's merge instructions.

## Step 44 — «Полисы» and «Документы» become real pages (2026-11-18, fork branch `feature/policies-documents-pages`)

The sidebar had placeholder links (`#policies`, `#documents`) since the fork started. They are pages now.

- **`/policies`** — every issued policy in one server-rendered list, with five totals above it: policies in
  the list, active now, ending within 30 days, premium sum, commission (КВ) sum. Filters: free text (client,
  policy number, insurer, product, car), insurer (real insurers from the database), policy status, payment
  status, end-date window (all / active / ending in 30 days / expired) and a «заканчиваются до» date. Each row
  shows the number with a status pill, insurer and product, client (link to the card), car, request link,
  dates with days left, premium and commission, and the payment status. Organization clients show their
  company name instead of «Без имени». Filters live in the query string, so the page needs no JavaScript.
- **`/documents`** — every client document: title, type, series/number, issuer, client link, car, issue and
  expiry dates, scan name and size with a download link (`…/documents/{id}/file`), and a current/archive
  pill. Filters by client name, car (make, model, plate, VIN), document type and «только текущие».
- Both pages reuse the sidebar, theme panel and «Выход»; the old `#policies` / `#documents` links are replaced
  on all six pages, and the pages have an active nav item. Data comes from two new services,
  `services/policy_directory.py` and `services/document_directory.py`; rows are plain dataclasses, money is
  formatted like analytics.
- CSS: filter bar, compact directory table (horizontal scroll inside the card on narrow screens), shared
  `.status-pill` tones (light palette for Standard, re-skinned for Gloss).
- Tests: `tests/test_policy_documents_pages.py` (16) — query parsing, row formatting and links, SQL joins and
  every filter, organization names, totals and money, both pages rendered through `TestClient` (rows, scan
  link, empty scan text, preselected filters, active nav), no placeholder links left, no external scripts.

Verified against a real PostgreSQL schema (a separate `check_44` schema, so the owner's data is untouched):
4 seeded policies and 3 documents rendered; `?expiry=expiring` returned 1 row, `?insurer=Согласие` 1 row,
`?document_type=passport` 1 row; a PDF scan uploaded through the API appeared on `/documents` with its
original Russian name and downloaded byte-for-byte; «Нет скана» shown for documents without a file.
Chromium at 1280 and 390 px in Standard and Gloss: no horizontal page scroll (the table scrolls inside its
card at 390 px). Full local run with `PYTHONUTF8=1`: 458 passed, 1 environment-only failure
(`test_migration_chain_renders_offline_sql`), Ruff and `node --check` clean.

## Step 45 — Themes «Тихий люкс» and «Обсидиан и шампань» (2026-11-18, fork branch `feature/premium-themes`)

The owner asked for two more themes with palettes from his files; both are in «Оформление» now, so the
theme list has four entries.

- **«Тихий люкс»** (light, warm): alabaster `#f6f5f0` background, white cards, ink text `#1c1917`, warm
  muted `#6f6862`, bronze accent `#9a7b2c` for bars/borders/focus. Primary buttons use a deeper bronze
  `#7f6420` with off-white text (5.5:1) and text links use `#7a5f1f` (5.3:1 on alabaster), because the raw
  bronze is only 3.7:1 on the background. The sidebar is warm ink.
- **«Обсидиан и шампань»** (dark premium): obsidian `#0b0d10` with a faint static gold glow, surfaces
  `#13161c`, champagne gold accent `#d4af37`, warm light text `#f2ede1`, muted `#a49c8d`; gold buttons carry
  near-black text (9.3:1). Gold-tinted borders, dark re-skin for tables, cards, dialogs, keyboard search,
  pipeline board, tags and status pills, the theme panel and the «Оформление» exit controls.
- **Wiring:** theme options added to all eight pages with theme panels; `theme.js` now reports Obsidian as a
  dark `color-scheme`; the accent and background pickers (and the gradient note) are hidden for both new
  themes because their palettes are fixed. Asset version `20261118-2`.
- **CSS:** both themes are expressed through the existing semantic variables (`--bg`, `--surface`, `--text`,
  `--border`, `--accent`, …) plus targeted rules for the components that still hard-code light colours
  (dashboard inline styles, `.pipeline-column`, `.global-client-search`, `.metric`, tables, dialogs, tags,
  scan/current tags, toasts, `--field-*` controls). The shared status pills got dark tones for Obsidian.
  Also fixed while checking: the directory pages' metric cards no longer stretch to a third of the screen
  (`.directory-page { align-content: start; }`) and their money values stay on one line.
- **Correction from step 44:** the document-type label map contained `passport`, which the CRM schema does
  not allow (a passport lives in the client's passport block, not in `client_documents`). The invalid entry
  is removed from `services/document_directory.py` and its tests now use the real `insurance_policy` type;
  the demo data was corrected too.
- Tests: `tests/test_premium_themes.py` (9) — exact palettes, four options and the asset version on every
  page, Obsidian's dark scheme in `theme.js`, hidden fixed-palette pickers, computed WCAG AA contrast for
  text/muted/link on luxe and text/muted/accent on obsidian, gold button contrast, dark re-skin of the
  hard-coded components, no external assets.

Verified in Chromium on the isolated `check_44` schema: all eight pages (`/`, `/clients`, `/pipeline`,
`/analytics`, `/policies`, `/documents`, `/settings/integrations`, `/settings/data`) in both themes at 1280
and 390 px — no horizontal page scroll; the client card and theme panel re-skin correctly, documents load
inside the card, theme switching through the panel applies immediately and survives a reload
(`localStorage`), and Obsidian sets `color-scheme: dark` (native form controls). Full local run with
`PYTHONUTF8=1`: 468 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 46 — «Задачи» becomes a real page (2026-11-18, fork branch `feature/tasks-page`)

The owner noticed that «Задачи» in the sidebar was not a page: it was `/#tasks`, so it opened the dashboard
and scrolled to the task block, which looked like the same page twice.

- **New page `/tasks`** — the whole task notebook, not the day view. The dashboard keeps «Требует внимания»,
  «На сегодня» and «Следующие 7 дней»; the page lists every task with filters: status (open/completed/all),
  due-date window (any/overdue/today/next 7 days), task type, and free-text search across the task title,
  client name (persons and organizations) and request title. Five counters (overdue, today, next 7 days,
  open, completed) are links to the matching filter. Rows show type, client and request links, dates, days
  left and annual recurrence; clicking a row opens the existing task dialog («Редактировать», «Удалить»,
  «Завершить»), and «Завершить» is also on the row. «+ Новая задача» opens the home page's creation dialog
  through the existing `/?newTask=1` deep link, so task creation lives in one place.
- **Services:** `list_tasks` now accepts `task_type`, `due_from`, `due_to` and a search `query` (joins
  clients/requests only when searching); new `task_counts` returns the six counters; `_client_name` shows an
  organization's name instead of an empty person name. Page rows and filters live in
  `services/task_directory.py`.
- **Navigation:** every page's «Задачи» item now points to `/tasks`; the dashboard keeps its `id="tasks"`
  block for the day overview, so the anchor is gone but the block stays. Asset version `20261118-3`.
- **CSS:** `.metric` and `.task-item` finally have base styles in `app.css` (previously only in the home
  page's inline `<style>`), so the tasks page and the directory pages look the same in Standard; the task
  detail/edit dialogs that `task-ui.js` draws at runtime get dark re-skins for Luxe and Obsidian.
- Tests: `tests/test_tasks_page.py` (12) — filter defaults/validation, row labels/links/days, organization
  names, SQL joins and every filter, counters against a fixed date, page rendering with counters and
  actions, no «Завершить» on completed tasks, `/tasks` links on every page, dashboard keeps the day view.

Verified in Chromium on an isolated `check_46` schema with five seeded tasks (overdue annual renewal,
today's follow-up, this week, far future, completed): filters returned the expected rows
(`completed` 1, `overdue` 1, `today` 1, `week` 2, `type=renewal` 1, organization search 1); the detail
dialog showed client/request/type; completing the overdue annual task created next year's open task (open
count stayed 4, completed grew to 2) while a non-recurring task disappeared from the open list (1 → 0);
«+ Новая задача» opened the creation modal. Screenshots of `/tasks` in all four themes at 1280 and 390 px:
no horizontal page scroll. Full local run with `PYTHONUTF8=1`: 480 passed, 1 environment-only failure, Ruff
and `node --check` clean.

## Step 47 — Redesign agreement and automatic request tasks (2026-11-18, fork branch `feature/redesign-step-1`)

The owner reviewed three references (AgencyZoom, HawkSoft, EZLynx) and the target 360° structure, then
approved the redesign plan. The agreement is saved in `docs/REDESIGN_PLAN.md`: the client card becomes a full
three-column customer page, one automatic task is created per request, and renewals get 60/30/14 tracking.
This step implements the first stage.

- **One task per request:** every `POST /api/clients/{id}/requests` now creates exactly one task
  «Взять в работу: <заявка>» (type `request`, due the next day, linked to the client and the request) in
  `services/automation.py`. The function is idempotent (a request can never get a second automatic task) and
  the `safe_...` wrapper swallows database errors so a failed task cannot lose the request. The request is
  committed before the task, so the two writes are independent.
- **One-click close:** `POST /api/tasks/{id}/dismiss` marks a task `cancelled` (the record stays, e.g. for a
  «снять напоминание» click); the existing `/complete` marks it done. A request moving to `issued`,
  `refused` or `cancelled` automatically closes its open automatic task — no orphan reminders.
- **Request dialog:** the «Задачи заявки» block with its manual «+ Задача» link (which jumped to the home
  page) is replaced by «Следующее действие» at the top of the dialog: the automatic task, its due date and
  two buttons «Сделано» / «Снять». Other open tasks (for example a renewal) stay below under «Другие задачи
  по заявке» with «Открыть». Nothing has to be linked by hand.
- **Labels and filters:** the new `request` type is labelled «По заявке» on the tasks page (filter option
  included) and in the task dialog; a dismissed task shows «Задача снята».
- Tests: `tests/test_request_auto_task.py` (11) — task creation and deadline, idempotency, the safe wrapper
  (happy path and swallowed database error), request creation wiring, terminal vs non-terminal statuses,
  dismiss API (200/404), request-dialog wiring (no manual task link left), type labels, constants.

Verified on a real PostgreSQL schema (`check_47`, separate from the owner's data): a request created through
the API got one open task due 19.11.2026; `dismiss` returned `cancelled`; a second request's task completed
through the API; a third request moved to `refused` closed its task automatically (`completed`). In Chromium
the request dialog showed «Следующее действие», «Сделано» and «Снять» in Standard and «Обсидиан и шампань»;
clicking «Снять» replaced the block with the empty-state hint. Full local run with `PYTHONUTF8=1`: 491
passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 48 — «Взять в работу» / «Отменить» instead of «Сделано» / «Снять» (2026-11-18, fork branch `feature/redesign-step-1b`)

The owner tried the new flow and got confused: «Сделано» looked like «take into work» but closed the task,
and «Снять» was only in the request dialog, not on the task he was looking at. He also gave the target
request statuses (saved in `docs/REDESIGN_PLAN.md`, stage 1b).

- **Task statuses:** `open` (Новая) → `in_progress` (В работе) → `completed` (Выполнена); `cancelled`
  (Отменена) can be reached from either active state. New endpoint `POST /api/tasks/{id}/start` moves a new
  task into work and keeps it in the active list; `dismiss` remains the one-click cancel. Taking the
  automatic request task into work also moves a `new` request to `data_collection` with a history entry, so
  the request visibly leaves the draft state.
- **Actions on the task itself:** the tasks page shows «Взять в работу» + «Отменить» for a new task and
  «Завершить» + «Отменить» for a task in work. The task detail dialog has the same buttons, and the client's
  task list too. The same two actions are mirrored in the request dialog under «Задача по заявке».
  None of the actions is hidden in another screen any more.
- **Lists:** the default task filter is «Активные» (new + in work); separate filters «Новые», «В работе»,
  «Выполненные», «Все». The dashboard and client pages also load active tasks, and the API accepts
  `status=active`. Counters use active tasks for overdue/today/week and count «Активных задач».
- Tests: `tests/test_request_auto_task.py` grew to 13 (take-into-work moves the request, 409 for a closed
  task), `tests/test_tasks_page.py` covers the new statuses, actions and counters.

Verified on an isolated `check_48` schema: a new request's task started as `open`; `POST /start` returned
`in_progress` and the request became `data_collection`; the tasks page showed a new row with «Взять в работу»
and in-work rows with «Завершить»; clicking «Взять в работу» reloaded the page into the in-work state; the
request dialog showed the same actions. Screenshots in Standard and «Обсидиан и шампань». Full local run with
`PYTHONUTF8=1`: 494 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 49 — taken tasks leave «Требует внимания»; no instruction in the task title (2026-11-18, fork branch `feature/redesign-step-1c`)

The owner took a task into work and saw two leftovers: it stayed in the dashboard's «Требует внимания», and
its title still said «Взять в работу: …».

- **Dashboard attention:** `/` now carries the task status in `data-status`. «Требует внимания» shows overdue
  active tasks and **new** tasks whose start date has come; a task already in work is not a decision any more,
  so it disappears from that block and appears only in «На сегодня» / «Следующие 7 дней». The counters and
  the metric filters use the same status-aware logic; the in-work task also gets «Завершить» / «Отменить» in
  the dashboard lists instead of the old single button.
- **Title:** the automatic task is created as «Заявка: <название>» — a neutral name, not an instruction.
  Migration `0034_request_task_title` renames existing automatic tasks from «Взять в работу: …» to
  «Заявка: …» (downgrade reverses it); `start_task` also renames a legacy title it meets, defensively.
- Tests: the dashboard harness now includes an in-work task and asserts it is not in the attention list but
  is still in today's/next lists; the tasks-page tests assert the dashboard rows carry status and one-click
  actions. Full local run with `PYTHONUTF8=1`: 495 passed, 1 environment-only failure, Ruff and `node --check`
  clean.

Verified on a schema stopped at revision 0033 with a legacy task: after `alembic upgrade head` its title
became «Заявка: ОСАГО — старая». In Chromium the home page showed a new task in «Требует внимания» with
«Взять в работу / Отменить»; after taking it, the attention block became empty, the task stayed in
«Следующие 7 дней» with «Завершить / Отменить», and every title read «Заявка: …».

## Step 50 — Request stages follow the agent's list (2026-11-18, fork branch `feature/request-stages`)

The owner named the stages of a policy request: Черновик, На расчёте, Ожидает документы / На проверке,
Андеррайтинг, Ожидает оплаты, Полис выпущен, plus Отклонена and Отменена. The plan mapping was approved and
implemented.

- **Vocabulary** (`services/request_statuses.py`): `draft`, `calculating`, `awaiting_documents`,
  `underwriting`, `awaiting_payment`, `issued`, `refused`, `cancelled`; the first five are active, the last
  three final. The model/schema default for a new request is now `draft`.
- **Rules:** «Полис выпущен» is still set only by recording a policy; from it only cancellation is allowed.
  «Ожидает оплаты» requires a quote actually handed to the client (the old awaiting-decision rule).
  Refused/cancelled requests can still be reopened; stages can be reordered. A new request starts as a draft;
  taking its automatic task into work moves it to «На расчёте». Creating a quote or calculation attempt keeps
  it on «На расчёте»; marking the quote sent moves it to «Ожидает оплаты».
- **Migration `0035_request_stages`:** rewrites `requests.status` and both columns of
  `request_status_history` (`new`→draft, `data_collection`→awaiting_documents, `calculation`→calculating,
  `offer_sent`/`awaiting_decision`/`issuance`→awaiting_payment); downgrade maps back best-effort.
- **UI:** the request dialog/status history, the client workspace, the pipeline board (8 columns, new
  «Андеррайтинг» column, «Ожидают оплаты» counter and confirmation), the dashboard (5 active-stage cards and
  the «Ожидают оплаты» block instead of «Ожидают решения»), CSV export, the browser-extension open-request
  filter and the status pills use the new labels. Asset versions bumped (`request-ui`, `client-workspace`,
  `pipeline`, `theme`).
- Tests: new `tests/test_request_stages.py` (vocabulary, schema rejects old codes, no old code at runtime,
  migration mapping, dashboard/pipeline/labels); the existing status-rule, quote-sent, dashboard, history,
  backup, export and auto-task tests were updated to the new stages.

Verified on an isolated `check_50` schema built at revision 0034 with one request in every old status: after
`alembic upgrade head` the six statuses and four history rows mapped exactly as planned. Through the API a new
request came back `draft`; taking its automatic task moved it to `calculating`; moving it to
`awaiting_payment` without a sent quote returned 409 with the Russian explanation, while `underwriting` was
accepted. In Chromium the pipeline showed the eight new columns, the dashboard five new stage cards and the
«Ожидают оплаты» block, and the request dialog subtitle read «ОСАГО · Андеррайтинг» in Standard and
«Обсидиан и шампань». Full local run with `PYTHONUTF8=1`: 502 passed, 1 environment-only failure, Ruff and
`node --check` clean.

## Step 51 — Customer 360° client page (2026-11-18, fork branch `feature/customer-360`)

The owner approved the reference layout and asked for the final status labels «Отклонена агентом» and
«Отменена клиентом» (the same codes, labels only). This step does both: the labels change everywhere, and the
long client modal gets a real 360° page in front of it.

- **Labels:** `refused` → «Отклонена агентом», `cancelled` → «Отменена клиентом» in the status vocabulary,
  request dialog, client workspace, pipeline, dashboard pills, status tones, CSV export and README. Codes,
  rules and the database are unchanged.
- **New page `/clients/{client_id}`** (`services/client_360.py`, `web.py`, `client_360.html`, `client-360.js`):
  - sticky header with name/type/birth date, click-to-copy contacts, «Позвонить»/WhatsApp, «Изменить
    карточку» and four KPI cards (active policies, premium, commission, open tasks);
  - three columns: left profile (personal data, addresses, current driver licence, vehicles, documents with
    scan links), centre (active policy tiles with a term progress bar and colour-coded days left, collapsible
    policy archive, «Следующее действие» from the earliest open task, recent requests, unified event timeline
    from requests/status history/policies/tasks/documents/quotes), right (coverage checklist from active
    policies, active quotes, quick actions);
  - clicking a client in the list (name, «Открыть», double-click) opens the page; plain
    `/clients?open=…` redirects to it, while `&request=…` and `&edit=1` still open the full dialog with the
    request or the editable form. Saving an edit returns to the 360° page;
  - values with dotted underlines copy on click, with a `navigator.clipboard` call and a
    `document.execCommand` fallback.
- No database migration: the page is assembled from existing tables and services. Tests:
  `tests/test_client_360.py` (9) — names, active/archive tiles and progress, coverage, timeline ordering,
  three-column rendering, 404, redirect, edit/request links and no external assets.

Verified on an isolated `check_51` schema with a full client (contacts, address, driver licence, vehicle, two
requests, active KASKO and expired OSAGO, two documents, an open request task and status history): the page
returned 200 with the policy tile «КАСКО · KASKO-778899», premium and commission, «Следующее действие»,
request statuses «Андеррайтинг»/«Полис выпущен», timeline and coverage; `/clients?open=…` redirected (302) to
the page; `&edit=1` opened the full client dialog; click-to-copy showed «Скопировано: +80091234567».
Chromium at 1400 and 390 px in Standard, «Тихий люкс» and «Обсидиан и шампань»: three columns on desktop,
one column on the phone, no horizontal page scroll. Full local run with `PYTHONUTF8=1`: 511 passed,
1 environment-only failure, Ruff and `node --check` clean.

## Step 52 — Saving a client no longer asks «Leave site?» (2026-11-19, fork branch `fix/client-save-unload`)

The owner saved an edited client and got the browser's native «Покинуть сайт? Изменения могут не сохраниться»
prompt. It came from the accidental-close guard in `shutdown.js`, which warned whenever any dialog was open;
the client editor still had its modal open when the app redirected to the 360° page after a successful save.

- `shutdown.js` now skips the `beforeunload` warning when `window.__crmAllowUnload` is set; deliberate
  navigations mark themselves instead of relying on the dialog already being hidden.
- `app.js` closes the client dialog and sets that flag before redirecting to the saved client; a failed save
  still keeps the dialog and its error message.
- Asset versions for `app.js` and `shutdown.js` bumped.
- Tests: `tests/test_shutdown.py` asserts the guard flag and the deliberate-navigation sequence.

Verified in Chromium on an isolated `check_52` schema: editing a client and pressing «Сохранить изменения»
produced no dialog at all, the page moved to `/clients/{id}` and the 360° card rendered. Full local run with
`PYTHONUTF8=1`: 512 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 53 — Saved driver licences are reused in requests (2026-11-19, fork branch `feature/request-license-reuse`)

The owner noticed that the client card already stores a ВУ, yet every new request asked for it again. The
obvious rule: pre-fill from the saved current licence, let the agent choose another saved licence or type it
by hand, and treat data edited in the request as the freshest current licence.

- **Pre-fill:** when a driver row is added, `request-ui.js` loads `/api/clients/{id}/driver-licenses` and fills
  the current ВУ (series, number, issue date, foreign country, A/B/C/D experience dates) from the saved current
  record. The most recent historical record is offered as the previous ВУ (checkbox enabled and filled). The
  select «ВУ из карточки клиента» lists every saved licence («Актуальное» / «Прежнее» with number and date) and
  fills the fields on choice; «Прежнее ВУ из карточки» does the same for the previous block. Manual entry
  stays available; the current/previous selects show the matching saved record when the fields match one.
  Changing the driver to another client clears the old client's licence and auto-fills the new client's data.
- **Write-back:** the request participant service calls
  `save_current_driver_license_from_request` after saving a driver. Identical data is skipped; changed data
  becomes the client's new current licence (holder name from the client), and the old current record stays in
  history. Database errors do not block the request — they are logged and rolled back separately.
- No database migration.
- Tests: `tests/test_request_driver_license.py` (7) — role-data mapping, payload validation, licence
  comparison, unchanged data does not duplicate, changed data becomes current with holder names, the service
  is called only for drivers, and the request form offers saved current/previous licences.

Verified on an isolated `check_53` schema with a client, a current ВУ (9909 123456, category B since 2012) and
a historical one (9809 654321): opening a new request pre-filled 9909 123456, its B experience and the
previous 9809 654321, with both selects pointing at the saved records. Editing the number to 777777 and saving
the request made 9909 777777 the new current licence while 9909 123456 and 9809 654321 stayed in history.
The request modal closed normally (no «Leave site?» prompt). Full local run with `PYTHONUTF8=1`: 519 passed,
1 environment-only failure, Ruff and `node --check` clean.

## Step 54 — The previous-licence checkbox can be unticked (2026-11-19, fork branch `fix/previous-license-uncheck`)

The owner could not remove the tick from «Указать предыдущее ВУ»: unticking re-rendered the driver row, and
the auto-fill logic immediately put the saved previous licence back into the empty fields and ticked it again.

- `hydrateDriverLicenses` now auto-fills the current and previous licences **only on the first render for a
  client** (`row.dataset.licenseAutoFilled`). Later re-renders (unticking the box, toggling «Иностранное ВУ»,
  and so on) keep the agent's choice.
- The marker is cleared only when the driver is changed to another client, so the new client's saved licences
  are pre-filled again.
- Choosing a saved licence from the dropdown still enables and fills the previous block deliberately.
- Tests: `tests/test_request_driver_license.py` asserts the one-time marker and the reset on driver change.

Verified in Chromium on an isolated `check_54` schema: the box starts ticked with the saved previous licence;
unticking hides the previous fields and stays unticked after the row is re-rendered by the foreign-licence
checkbox; choosing a saved licence from the list still fills and ticks it. Full local run with
`PYTHONUTF8=1`: 519 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 55 — A request opens on its own page (2026-11-19, fork branch `feature/request-page`)

The owner opened a request from a task or the dashboard and got a chain: the clients tab, the client card and
then the request card. Closing the request left the client card open, and closing that left him on the clients
tab — not where he was working.

- **New page `/requests/{request_id}`** (`request_page.html`): only the request card, the sidebar and the theme
  controls; there is no client card and no client list behind it. The page includes the existing request modal,
  `request-ui.js` and `task-ui.js`, and exports `window.openRequestEditor` so the page opens the request itself.
- **Closing returns to the source:** `closeRequest` in page mode calls `history.back()` when the referrer is
  the same site, otherwise `/clients`. Closing by the ×, the «Закрыть» buttons or the backdrop all follow it.
- **Every request link points to the page:** search results (requests and policies), the tasks page and
  directory `request_url`, the dashboard task/awaiting/expiring blocks, the policy directory, the client-360
  requests list, the client workspace policy/history links and the pipeline card («Открыть заявку»).
- **Old links:** `/clients?open=…&request=…` no longer opens the client card first; the request dialog is the
  only thing that opens. The redundant client-opening step was removed from the deep-link handler.
- Tests: `tests/test_request_page.py` (4) — page rendering and 404, close-returns behaviour, no client modal,
  and links on dashboard/pipeline; existing link tests updated.

Verified in Chromium on an isolated `check_55` schema: from `/tasks` the request link opened
`/requests/6111…` with the request modal and **no** client modal in the DOM; closing it returned to `/tasks`;
the old `/clients?open=…&request=…` link opened only the request. Full local run with `PYTHONUTF8=1`: 523
passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 56 — Policy drawer and renewals 60/30/14 (2026-11-19, fork branch `feature/policy-renewals`)

Stage 3 of the redesign: the policy gets a real card without leaving the page, and expiring policies get a
single place where the agent can call, decide and renew.

- **Policy drawer** (`policy-drawer.js`, CSS in `app.css`): opens from the policy number on `/policies`, from
  policy tiles and archive rows on the Customer 360° page and from «Карточка» on `/renewals`. It is a
  slide-over with status, insurer, number, premium/commission, a term progress bar and days left, payment,
  vehicle, request and client, plus «Продлить в 1 клик», «Открыть заявку», «Клиент» and «Задача по полису»
  (creates a task due tomorrow through the existing task API). Closing by ×, backdrop or Escape keeps the page.
- **Backend:** `services/renewals.py` builds the renewal rows (60/30/14, later-policy exclusion from the
  dashboard rule), the policy card and the renewal request; `GET /api/policies/{id}` and
  `POST /api/policies/{id}/renew` expose them. No migration.
- **Renewal request:** one click creates a draft request titled «Продление: <insurer> — <client>» with the
  policy's client, vehicle, participants and product data, and the automatic task; a second click returns the
  existing open request instead of duplicating it. The policy term shifts by one year.
- **Renewals page `/renewals`:** metrics for 14/30/60 and total premium, three sections with client, car,
  end date, days left, premium/commission and actions; empty state; link in the sidebar on every page.
- **Automatic renewal task** is now created 60 days before the policy ends (was 30), matching the tracker.
- Tests: `tests/test_renewals.py` (8) — renewal dates, 60/30/14 grouping and premium sum, page rendering and
  row actions, policy detail/renew API and 404s, drawer wiring on all three pages, sidebar link; the renewal
  task test now expects the 60-day schedule.

Verified on an isolated `check_56` schema with two active policies (10 and 46 days left) and one expired:
`/renewals` showed 1 / 0 / 1 and 102 000,00 ₽, the red zone with «осталось 10 дн.», and the drawer opened from
the renewals page, `/policies` and the 360° page with the right policy and actions. «Продлить» created the
draft renewal request and navigated to its page; the participants were copied. Standard/Obsidian and 1400/390
px showed no horizontal page overflow. Full local run with `PYTHONUTF8=1`: 531 passed, 1 environment-only
failure, Ruff and `node --check` clean.

## Step 57 — Import of clients and tasks from Excel/CSV, Russian README, n8n/LLM plan (2026-11-19, fork branch `feature/import`)

The owner asked for a real migration path from other CRMs, a plan for the optional n8n/LLM work, and a Russian
README.

- **Import service** (`services/imports.py`): CSV (UTF-8/Windows-1251, `;`/`,`/tab/`|`, auto-detection) and
  `.xlsx` (including Excel date serials) using only the standard library, so the owner does not need to
  reinstall dependencies. Old `.xls` gets a clear message to save as `.xlsx`/`.csv`.
- **Configurable mapping:** Russian and English header synonyms suggest field mapping; the agent can change
  every field in the UI. Clients: name/organization, birth date, phone, e-mail, passport fields, comment.
  Tasks: title, description, dates, type, and client matching by phone/e-mail/name.
- **Preview and safe run:** two-step flow with a temporary file token. Preview shows the first rows and counts
  create/update/skip/error; duplicates are found by phone → e-mail → passport → name+birth (or one chosen key).
  Duplicate mode is skip or careful update (existing contacts are kept, empty fields are not erased). Tasks
  skip unknown clients by default and do not duplicate the same title/client/due date. Limits: 10 MB, 5 000
  rows; errors are reported by row number.
- **UI** `/settings/import` linked from «Данные»: upload, mapping grid, kind-specific options, preview table,
  result report. **API:** `POST /api/imports/preview`, `/api/imports/{token}/preview`,
  `/api/imports/{token}/run`; no new dependencies and no migration.
- **Tests:** `tests/test_imports.py` (10) — CSV/CP1251 parsing, XLSX inline strings, mapping suggestions,
  dates/phones, duplicate and bad-phone preview, client and task runs, page/link wiring.
- **README.md is now Russian** and rewritten around the current product: quick start, features, import,
  renewals, automation plan, development commands, limitations and documentation links.
- **n8n/LLM scenarios** are recorded in `docs/N8N_LLM_SCENARIOS.md` and summarised in Russian in
  `docs/WISHLIST.md`: daily digest, renewal control, backups, website forms, calendar, messaging, LLM drafts
  and OCR, with the API-token/audit/idempotency prerequisites and human-confirmation rules.

Verified on an isolated `check_57` schema: CSV clients preview showed create 1 / skip 1 (existing phone) /
error 1 (bad phone) and imported exactly that; tasks matched a client by phone, created one task and skipped
the unknown client; the UI imported two clients from CSV and one from `.xlsx` (Excel date read as
18.02.1982), and the database ended with five clients and one task. Full local run with `PYTHONUTF8=1`: 541
passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 58 — Agent notes on the client card (2026-11-19, fork branch `feature/client-notes`)

Stage 4 of the redesign, first part: the agent can write down what must not be forgotten about a client, next
to the client's policies and timeline.

- **New table `client_notes`** (migration `0036_client_notes`, working `downgrade`): client, text (up to 2 000
  characters), pinned flag, timestamps; deleting a client removes its notes. The generic backup picks the table
  up automatically, so notes travel with the rest of the data.
- **Service `services/client_notes.py`:** list (pinned first, then newest), create, update (text and/or pin),
  delete; nothing leaves the PC.
- **API:** `GET/POST /api/clients/{id}/notes`, `PUT/DELETE /api/clients/{id}/notes/{note_id}`; 404 for an
  unknown client or note, 422 for empty text and for an update without fields.
- **Customer 360° page:** a «Заметки агента» card in the right column — textarea form («+ Заметка»), notes with
  time, a pinned marker, «Закрепить/Открепить», «Изменить» and «Удалить» with confirmation; a status line
  confirms each action. The block is server-rendered for the first paint and refreshed through the API after
  every change (`client-notes.js`).
- **Timeline:** every note is an event «Заметка» with a one-line preview, so the client history stays in one
  place.
- Tests: `tests/test_client_notes.py` (9) — preview/truncation, notes in the timeline, schema validation, page
  rendering with a pinned note, API list/create/update/delete, 404/422 paths, template and asset wiring,
  migration chain. All other asset versions were bumped to `?v=20261119-2`.

Checked in Chromium on a `check_58` schema (migration applied, downgraded to `0035` and upgraded again): three
notes showed in the card and the timeline, adding, pinning, editing and deleting through the UI worked, the
backup JSON contained the note rows. Standard/Obsidian at 1400 and 390 px had no horizontal overflow and no
console errors. Full local run with `PYTHONUTF8=1`: 550 passed, 1 environment-only failure, Ruff and
`node --check` clean.

## Step 59 — Message templates and «Написать клиенту» (2026-11-19, fork branch `feature/message-templates`)

Stage 4, second part: reusable client texts with placeholders, a panel to prepare a message from a client card,
and a log of what the agent actually sent.

- **New tables** (migration `0037_message_templates`, working `downgrade`): `message_templates` (name, body) and
  `sent_messages` (client, optional template, channel, text, time; deleting a client removes its log). The
  migration seeds three starting templates — «Продление полиса», «Запрос документов», «Оплата полиса» — so the
  owner has something to work with from the first launch.
- **Placeholders:** `{{client_name}}`, `{{first_name}}`, `{{last_name}}`, `{{phone}}`, `{{today}}`,
  `{{insurer}}`, `{{product}}`, `{{policy_number}}`, `{{premium}}`, `{{policy_end_date}}`, `{{vehicle}}`,
  `{{request_title}}`. Unknown placeholders are left visible instead of silently disappearing.
- **Service `services/message_templates.py`:** local rendering, values from the client plus an optional policy
  or request, WhatsApp/Telegram links, template CRUD and the send log. The CRM sends nothing by itself.
- **API:** `GET/POST /api/message-templates`, `PUT/DELETE /api/message-templates/{id}`,
  `POST /api/clients/{id}/compose-message`, `POST /api/clients/{id}/messages`; validation errors stay 422, an
  unknown client/template/foreign policy or request is 404.
- **«Написать клиенту» drawer** on the Customer 360° page: template, context (client only, an active policy or
  a request), editable text, «WhatsApp», «Telegram», «Скопировать текст», a link to the templates page. Opening
  a messenger and recording the fact are separate steps, so nothing is logged when the agent just copies a
  draft. Sent messages appear in the timeline as «Сообщение».
- **Templates page `/settings/templates`** (linked from «Данные» and from the drawer): list, create, edit,
  delete, and one-click variable chips that insert `{{placeholders}}` at the cursor.
- **Shared helper:** `clients.client_display_name` now holds the person/organisation name rule used by the
  client page, renewals and messages instead of a fourth copy.
- Tests: `tests/test_message_templates.py` (12) — rendering and unknown placeholders, link normalisation,
  schema validation, templates page, CRUD API, compose API, message log API, drawer wiring, migration chain,
  shared name helper, placeholder values.

Checked in Chromium on a `check_59` schema (migration applied, downgraded and applied again): the three seeded
templates loaded, «Продление полиса» + policy produced the real text with insurer, product, number, premium and
end date; WhatsApp and Telegram links were built from the client's contacts; «Скопировать текст» logged the send
and it appeared in the timeline. The templates page created, renamed and deleted a template through the UI.
Standard/Obsidian at 1400 and 390 px had no horizontal overflow and no console errors. Full local run with
`PYTHONUTF8=1`: 562 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 60 — Editing the 360° blocks in mini-panels (2026-11-19, fork branch `feature/client-block-edit`)

Stage 4, third part: the agent no longer leaves the client card to fix a passport, an address, a licence or a
car, and a data change next to active policies turns into a task instead of being forgotten.

- **Four mini-panels** (`client-blocks.js`, one slide-over with a form per block): «Личные данные» (names,
  birth date, passport, INN, comment; for organisations — name, INN, comment), «Адрес» (address text and
  postal code; the parsed region/city/street parts are cleared when the text changes, so they never contradict
  it), «Водительское удостоверение» (series, number, dates, issued by, categories A–D, foreign licence) and
  «Автомобиль» (make, model, year, plate, VIN, body/chassis numbers, comment). Each block has its own
  «Изменить» button; «Объекты страхования» also offers «Добавить» and a per-car edit button.
- **Existing APIs, no new endpoints:** `PUT /api/clients/{id}`, `POST/PUT /api/clients/{id}/addresses`,
  `POST /api/clients/{id}/driver-licenses` and `PUT /api/driver-licenses/{id}`,
  `POST /api/clients/{id}/vehicles` and `PUT /api/vehicles/{id}`. The vehicle form keeps the document fields
  (ПТС/СТС, category, foreign registration) it does not show, so saving a plate never erases them.
- **Cascading warning:** after a passport/organisation change or a vehicle change, the panel counts the
  client's active policies; if there are any, it offers «Создать задачу» (a `policy` task «Изменение данных в
  полисе: <клиент>» due tomorrow) or «Продолжить без задачи». Nothing is created silently.
- **Bug fixed on the way:** `update_driver_license` replaced licence categories by clearing and re-adding them,
  which hit `uq_driver_license_category` on the insert and returned 500; the rows of categories that stay are
  now updated in place.
- Tests: `tests/test_client_block_edit.py` (8) — buttons and drawer markup on the page, the API paths used,
  the passport/vehicle change detection, the task wording and API call, Russian labels, the licence category
  row reuse, the asset version.

Checked in Chromium on a `check_59` schema: the comment, passport number, address, licence and plate were all
saved through the panels and reappeared on the card; a passport change with one active policy showed the
warning and «Создать задачу» created the task; a plate change showed the same warning and «Продолжить без
задачи» saved without one; the JSON APIs confirmed the stored values. Standard/Obsidian at 1400 and 390 px had
no horizontal overflow and no console errors. Full local run with `PYTHONUTF8=1`: 570 passed, 1 environment-only
failure, Ruff and `node --check` clean.

## Step 61 — Timeline filters on the client card (2026-11-19, fork branch `feature/timeline-filters`)

Stage 4 closes with the timeline filters promised in the plan: the client history now has chips «Все / Заявки /
Полисы / Задачи / Документы / Заметки / Сообщения» above the list.

- **Grouping without new fields:** `TIMELINE_GROUPS` maps each event kind (request, status, quote, policy,
  task, document, note, message) to one filter group, so status changes and quotes live under «Заявки».
- **Page:** the chips and a `data-timeline-group` attribute on every event are rendered server-side; the
  filter itself is instant and local (`client-timeline.js`), with «Событий этого типа нет.» when a group is
  empty and «Все» restoring the list.
- Tests: `tests/test_client_timeline_filters.py` (4) — every kind has a group, chips and groups on the page,
  the toggle script, current asset versions. All asset versions were bumped to `?v=20261119-5`.

Checked in Chromium at 1400 and 390 px: 12 events showed under «Все», «Заметки» left exactly the one note,
«Документы» showed the empty message, «Все» restored all 12; no page overflow and no console errors. Full local
run with `PYTHONUTF8=1`: 574 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 62 — Saved import column profiles (2026-11-19, fork branch `feature/import-profiles`)

The owner imports from the same sources repeatedly; mapping the same columns by hand every time was the last
friction of the import flow.

- **New table `import_profiles`** (migration `0038_import_profiles`, working `downgrade`): name (unique),
  kind (clients/tasks), the field → header mapping, import options (duplicate mode, task defaults) and
  timestamps. The generic backup includes it automatically.
- **Service `services/import_profiles.py`:** list (by kind), create, update, delete with a duplicate-name
  error in Russian; `apply_profile_mapping` matches the saved header names to a new file through the same
  normalisation as the importer (`ё`→`е`, punctuation and case ignored) and reports the headers that are not
  there.
- **API:** `GET /api/import-profiles?kind=…`, `POST`, `PUT /api/import-profiles/{id}`,
  `DELETE /api/import-profiles/{id}`; 400 for a duplicate name, 404 for an unknown profile, 422 for an empty
  mapping.
- **Import page:** a «Профиль колонок» block — choose a profile, «Применить профиль», «Сохранить текущее
  сопоставление» under a name (a matching name asks to replace), «Удалить профиль». Applying a profile
  overrides the fields it knows, keeps automatic suggestions for the rest, names the missing columns and
  refreshes the preview; the options (duplicates, task defaults) come from the profile too.
- Tests: `tests/test_import_profiles.py` (9) — schema validation and cleanup, loose header matching with
  `ё`/punctuation, kind field sets, CRUD API and its error paths, page/script wiring, migration chain.

Checked in Chromium on a `check_62` schema (migration applied, downgraded to `0037`, applied again): saving a
profile from the first CSV, then applying it to a second file with the same columns restored manually changed
mapping and reported the missing «Почта»/«Комментарий»; the profile was listed by the API and deleted through
the UI. Standard/Obsidian at 1400 and 390 px had no horizontal overflow and no console errors. Full local run
with `PYTHONUTF8=1`: 583 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 63 — API token and activity journal for n8n (2026-11-19, fork branch `feature/api-events`)

The owner keeps n8n locally, so the CRM now has the two prerequisites from `docs/N8N_LLM_SCENARIOS.md`: a
token that proves an automation request comes from the owner, and a journal of what happens in the CRM.

- **Provider `automation`** in the integrations registry: «Интеграции» → «Автоматизация — n8n и другие
  локальные сценарии (API-токен)». «Создать API-токен» generates a random bearer token, stores it encrypted
  (same mechanism as the browser-extension pairing code) and shows it once; a new token invalidates the old
  one. The card explains `Authorization: Bearer <токен>` / `X-Automation-Token` and the endpoints.
- **New table `activity_events`** (migration `0039_activity_events`, working `downgrade`): kind,
  entity/client/request links, title, JSON payload, source and timestamp, indexed by time and kind. The generic
  backup includes it automatically.
- **Journal writes** happen inside the caller's transaction (a rolled-back action leaves no trace):
  `client.created`, `request.created`, `request.status_changed` (from/to/source), `policy.issued`
  (number/premium/status), `task.completed`, `message.sent` (channel/template).
- **Protected automation API**: `GET /api/automation/ping` and `GET /api/automation/events` with `since`
  (ISO 8601), `kind`, `client_id` and `limit` filters; 401 without a valid token, 400 for a bad `since`.
- Tests: `tests/test_activity_events.py` (11) — journal row building and title limit, serialization with
  Russian labels, status-change journaling, the provider registry, token generation, 401/200 paths, the `since`
  filter, page wiring and the migration chain. Existing fake-session tests learned that a session may now
  receive an `ActivityEvent` next to a task/history row.
- Found while testing: a repeated policy (`insurer_name` + `policy_number`) could leave the session in a
  failed transaction and return 500 instead of the friendly «Полис уже записан» — noted for the wishlist; the
  normal duplicate path still reports it as before.

Checked on a `check_63` schema (migration applied, downgraded to `0038`, applied again): a client, request,
status change, policy, task completion and sent message produced six journal kinds; without a token the events
endpoint returned 401, with the generated bearer token 200 and the expected labels; `kind` filtering and a bad
`since` behaved; the backup contained the journal rows. In Chromium the integration card showed the token
button, produced a 43-character token and stayed within the screen at 390 px in Standard and Obsidian (a wide
token input was fixed with `max-width: 100%`). Full local run with `PYTHONUTF8=1`: 594 passed, 1
environment-only failure, Ruff and `node --check` clean.

## Step 64 — «Сводка дня» and the n8n example workflow (2026-11-19, fork branch `feature/daily-summary`)

The owner confirmed n8n runs locally, so the CRM now has the «сводка дня» endpoint promised by the automation
plan, the same summary as a page, and an importable workflow.

- **Service `services/daily_summary.py`:** overdue and today's tasks (from `list_tasks`), renewals 60/30/14
  (the same `list_renewal_candidates` as the renewals page), and requests without movement for more than three
  days (non-terminal, `updated_at` older than the cutoff). Builds counts, a ready-to-send Russian text and a
  JSON payload — one source of truth for the page and n8n.
- **Page `/summary`:** metrics, overdue/today lists with links to requests, renewal table with the red 14-day
  zone, stalled requests; «Скопировать текстом» copies the summary for Telegram or an e-mail; a footnote names
  the automation endpoint. The page is in the sidebar on every page.
- **API `GET /api/automation/daily`** (same bearer token, 401 without it) returns `today`, `counts`, `text`,
  `overdue`, `today_tasks`, `renewals`, `stalled`.
- **n8n example** `docs/n8n/daily-summary.workflow.json`: schedule at 08:00 → HTTP Request to the daily endpoint
  → Telegram with `{{ $json.text }}`. `docs/N8N_LLM_SCENARIOS.md` explains the Header-Auth credential, marks the
  finished prerequisites and what is still missing (idempotency keys for write scenarios).
- Tests: `tests/test_daily_summary.py` (7) — counts and text, JSON payload, task splitting with reused
  renewals, page rendering, token-protected endpoint, sidebar link on every page, the copy script.

Checked on the `check_63` schema with two overdue and three today's tasks, one policy 10 days from the end and
one stalled request: the endpoint and the page showed the same 2 / 3 / 1 / 0 / 0 / 1; copying worked; Standard
and Obsidian at 1400 and 390 px had no page overflow and no console errors (the summary cards got their own
scoped styles because the home page keeps its legacy inline block). Full local run with `PYTHONUTF8=1`: 601
passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 65 — Two small wishes: policy-linked tasks and a friendly duplicate policy (2026-11-19, fork branch `feature/wishlist-small`)

Two items from `docs/WISHLIST.md` that the owner hit in practice.

- **Renewal tasks now know their policy.** `tasks.policy_id` (migration `0040_task_policy_link`, working
  `downgrade`, FK to `issued_policies` with `SET NULL`) is filled by the automatic renewal task, by the «Задача
  по полису» button in the policy drawer, and can be set in the tasks API; follow-up annual tasks keep the link.
  Duplicate detection for renewal tasks now uses the policy id, with a title fallback for tasks created before
  the migration and for the backfill. `TaskRead` exposes `policy_id`.
- **Duplicate policy is a normal error, not a 500.** When the same insurer + policy number is recorded twice,
  the service now flushes the policy before the optional renewal task touches the session and rolls back, so the
  agent sees «Полис этой страховой компании с таким номером уже записан.» with a 400 instead of an internal
  error. (Previously a failed renewal-task savepoint could leave the session unusable.)
- Tests: `tests/test_task_policy_link.py` (6) — schema and service carry the link, creating/clearing it, the
  drawer payload, the flush ordering and the migration chain; renewal-task and backfill fakes now include a
  policy id, and `_task_read` tolerates old task doubles without the column.

Checked on a `check_65` schema (migration applied, downgraded to `0039`, applied again): recording a policy
created a renewal task whose `policy_id` matched it; booking the same insurer+number returned 400 with the
Russian message; a manual task created with `policy_id` kept it in the API and in the backup JSON. In Chromium
the policy drawer's «Задача по полису» created a task with the policy link and a toast, no console errors. Full
local run with `PYTHONUTF8=1`: 607 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 66 — Client export and the «Опасная зона» (2026-11-19, fork branch `feature/danger-zone`)

The owner asked for two things on the «Данные» page: a way to move the whole client base somewhere else, and a
place to really delete data instead of only archiving clients. No migration in this step.

- **Client export** (`services/clients_export.py`): `GET /api/export/clients.csv` and
  `GET /api/export/clients.xlsx`. CSV is UTF-8 with BOM and «;», so Excel opens it with a double click; XLSX is
  a real workbook built with the standard library only (content types, workbook, styles, inline-string sheet).
  Columns match the import synonyms (Фамилия, Имя, Отчество, Организация, Дата рождения, Телефон, E-mail,
  Серия/Номер паспорта, Дата выдачи, Кем выдан, Комментарий) plus type, address and creation date. Values that
  Excel would treat as formulas are prefixed with an apostrophe. The exported XLSX is parsed by the CRM's own
  importer in tests, so the round-trip is guaranteed.
- **Danger zone** (`services/maintenance.py`, «Данные» → «Опасная зона»): buttons «Удалить выбранных» /
  «Удалить всех клиентов», «Удалить все заявки», «Удалить все задачи», «Удалить все документы» and «Удалить
  всё» (full reset). Each action writes a full JSON safety copy to `data/backups` first; if the copy cannot be
  written, the action is refused (409). Every action needs a confirmation: a `confirm: true` flag or, for the
  full reset, the typed word «УДАЛИТЬ».
- **What is deleted:** selected clients go with their requests (status history, calculations, quotes), policies,
  tasks, contacts, notes, messages, documents and scan files; vehicles without another client and not used by
  an insured object are removed too. «Все заявки» keeps issued policies and tasks (they lose only the request
  link). «Все документы» removes the rows, the request-document selections and the files on disk. The full reset
  wipes all business tables and document files but keeps `integration_settings`, `message_templates` and
  `import_profiles` — the CRM is clean, the n8n token and the owner's texts survive. The safety copy timestamp
  includes microseconds, so several actions in one minute do not overwrite each other.
- **API:** `POST /api/maintenance/clients/delete`, `/requests/delete`, `/tasks/delete`, `/documents/delete`
  and `/reset`, all 400 without confirmation and 409 when the safety copy fails.
- Tests: `tests/test_clients_export.py` (7) and `tests/test_maintenance.py` (10) — CSV/XLSX content and import
  round-trip, endpoints, safety-copy writing and refusal, preserved configuration, confirmations and the page
  wiring.

Checked on a `check_66` schema with two clients, a request, a policy, three tasks, a document with a scan, a
note, a sent message, an import profile and an automation token: the export contained both clients (XLSX parsed
back with the same headers); deleting tasks, requests and documents removed exactly those rows and the scan
file; deleting one selected client removed only it; the full reset left `message_templates = 3`,
`import_profiles = 1`, `integration_settings = 1` and zero business rows. Five actions produced five distinct
safety copies. In Chromium the buttons worked with confirmations and the «УДАЛИТЬ» prompt, the result message
showed the copy path; Standard/Obsidian at 1400 and 390 px had no page overflow and no console errors. Full
local run with `PYTHONUTF8=1`: 624 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 67 — A client's policy from another agent (2026-11-19, fork branch `feature/external-policy`)

A new client often already has a policy bought elsewhere and ending in half a year. The agent needs to record
it, see it on the card, and be reminded before it expires.

- **New column `issued_policies.source`** (migration `0041_policy_source`, working `downgrade`): `crm` for
  policies issued through a request, `external` for the ones the client brought. Existing rows become `crm`.
- **Adding a policy to a client:** «Карточка клиента» → «Полисы» → «+ Полис» opens a drawer with insurer,
  product, number, premium, optional commission, issue date, start and end dates, payment status, optional car
  from the client's vehicles and a comment. `POST /api/clients/{id}/policies` creates it with no request;
  duplicate insurer+number is reported as a normal 400. No migration of the request structure is needed.
- **Reminder:** a renewal task is created immediately with the standard 60-day-before-the-end due date (the
  same rule as CRM policies) and linked to the policy (`policy_id`, no request); the backfill on
  «Интеграции» also covers external policies. So the policy appears on `/renewals` in the 60/30/14 buckets and
  in the daily summary when its time comes.
- **Renewal:** «Продлить в 1 клик» on an external policy now creates a renewal request and fills in the client
  as policyholder/owner and the car from the policy (previously it only worked for policies with a request).
- **Where the policy shows up:** the client card's policy tile with a «внешний» tag, the archive, the policy
  drawer («Источник: внешний полис»), the `/policies` catalog and `/renewals`; the timeline labels its event
  «Внешний полис».
- **Sales numbers stay honest:** external premiums and commissions are excluded from the analytics premium,
  commission, monthly chart, insurers and products, and from the client card's «Премия»/«КВ» KPI (tooltips
  explain that only CRM policies count). Active-policy counts, coverage, renewals and reminders include them.
  The portfolio ZIP gained a «Источник» column.
- Tests: `tests/test_external_policy.py` (11) — schema, renewal task dates and idempotency, API 201/400/404,
  drawer markup and script, analytics filter, renewal row marking, portfolio source column, migration chain.

Checked on a `check_67` schema (migration applied, downgraded to `0040`, applied again): a policy ending
19.05.2027 was added to a client with a car and got a renewal task due 20.03.2027; the card showed the
«внешний» tag, the drawer «Внешний полис», `/renewals` showed a short external policy; «Продлить» produced a
request with 2 participants and the car; analytics premium counted only the CRM policy (10 000,00, not
67 450,50) and the backup stored both sources. In Chromium the drawer pre-filled today's date and a one-year
term, saved the policy, and the card/policies page showed it; Standard/Obsidian at 1400 and 390 px had no
overflow and no console errors. Full local run with `PYTHONUTF8=1`: 634 passed, 1 environment-only failure,
Ruff and `node --check` clean.

## Step 68 — Client card opens again when a calculation is active (2026-11-19, fork branch `fix/timeline-quote-row`)

Right after the update the owner opened a client with an active quote and got a 500. The timeline used to read
`created_at` and `premium_amount` from a live quote, but the client card passes prepared `QuoteRow` objects
(they have `premium_text` instead). Both reads now come from the prepared row, with a fallback for an ORM quote
and for an old row without a date.

- Tests: the client-360 timeline test now feeds a `QuoteRow` with a date and without one, so a regression
  fails in pytest instead of in the browser.
- Verified on a `check_68` schema with a real snapshot, calculation attempt and quote: `/clients/<id>` opened
  with 200 and the timeline showed «Согласие · 42 000,00 ₽» as «Расчёт». Full local run with `PYTHONUTF8=1`:
  635 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 69 — Editing and deleting a policy (2026-11-19, fork branch `feature/policy-edit`)

The policy drawer could only be looked at; a wrong date or number had no way back. Now it has «Изменить» and
«Удалить». No migration.

- **Edit (`PUT /api/policies/{id}`):** insurer, product, number, status, payment, premium, commission, issue
  date, start and end dates, car and notes. A duplicate insurer+number is the usual 400 with the Russian
  message. Editing does not change the linked request's status. The open renewal reminder follows the policy:
  its title and dates are recalculated, it is created if missing and cancelled when the policy becomes
  cancelled/expired or already ended. The event «Полис изменён» goes to the journal.
- **Delete (`POST /api/policies/{id}/delete`, `confirm: true`):** writes a full safety copy first (409 if it
  cannot be written), cancels open reminders linked to the policy, journals «Полис удалён» and removes the
  record. The request (if any) stays as it was; the car is untouched.
- **Drawer:** the action bar has «Изменить» and «Удалить»; the edit form is pre-filled (car select loaded from
  the client's vehicles, empty commission stays empty), shows server validation errors, and reloads the page
  after save/delete. Both actions work from `/policies`, `/renewals` and the client card.
- Tests: `tests/test_policy_edit.py` (8) — schema, PUT/DELETE API paths and errors, service wiring for the
  reminder sync, safety copy and journal, the vehicle in the policy card, drawer markup and script.

Checked on a `check_69` schema: editing the end date from 01.06.2027 to 01.08.2027 moved the reminder from
02.04.2027 to 02.06.2027; setting the policy cancelled cancelled the reminder; the duplicate edit returned 400;
delete without confirmation returned 400, and with it the policy disappeared, the reminder was cancelled and a
safety copy was written. In Chromium the drawer form was pre-filled (status «Действует»), the new premium
11 111,00 appeared after saving, and the delete removed the policy with a confirmation; Standard/Obsidian at
1400 and 390 px had no overflow and no console errors. Full local run with `PYTHONUTF8=1`: 643 passed, 1
environment-only failure, Ruff and `node --check` clean.

## Step 70 — Configurable refusal reasons and analytics (2026-11-19, fork branch `feature/refusal-reasons`)

The owner wanted to know why clients leave. Requests could be moved to «Отклонена»/«Отменена» without any
reason, and analytics said nothing about it.

- **New table `refusal_reasons`** (migration `0042_refusal_reasons`, working `downgrade`) with six seeded
  reasons («Слишком дорого», «Выбрал другую компанию», «Передумал страховаться», «Не подошли условия»,
  «Отказ страховой», «Другое»); `requests` gained `refusal_reason_id` (FK `SET NULL`) and
  `refusal_comment`.
- **Settings page `/settings/reasons`** (linked from «Данные»): add, rename, hide/show and delete reasons;
  hidden reasons are not offered for new choices but stay in old requests.
- **Request card:** for refused/cancelled requests a «Причина отказа/отмены» block appears with the active
  reasons and a comment; saving calls `POST /api/requests/{id}/refusal` (400 for a non-terminal request).
  The main request save also stores a reason when the status becomes terminal and clears it otherwise.
- **Analytics:** a «Причины отказа и отмены» block groups terminal requests of the period by reason, showing
  count, share and how many have no reason.
- **API:** `GET/POST /api/refusal-reasons`, `PUT/DELETE /api/refusal-reasons/{id}`,
  `POST /api/requests/{id}/refusal`; duplicate labels give 400.
- Tests: `tests/test_refusal_reasons.py` (9) — schema, settings page, reasons CRUD/errors, request refusal
  endpoint, service terminal-only rule, request UI block, analytics rendering, data-page link, migration.
  Analytics tests learned the new query order and the refusal block.

Checked on a `check_70` schema (migration applied, downgraded to `0041`, applied again): six seeded reasons
loaded; refusing a request with «Слишком дорого» and a comment stored both; a reason sent to a non-terminal
request returned 400; a new reason was created, hidden and deleted; `/analytics` showed the reason distribution
and `/settings/reasons` listed the list; the backup contained the reasons and the request link. In Chromium the
refused request page showed the block, the reason was changed and saved («Сохранено.»); the settings page
created, hid and deleted a reason; Standard/Obsidian at 1400 and 390 px had no overflow and no console errors.
Full local run with `PYTHONUTF8=1`: 652 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 71 — Idempotency keys for n8n write requests (2026-11-19, fork branch `feature/idempotency`)

n8n can retry after a timeout. Without protection a retry would create a second client, request or task.

- **New table `idempotency_keys`** (migration `0043_idempotency_keys`, working `downgrade`): key (primary),
  method, path, stored status/type/body and time; the generic backup includes it.
- **HTTP middleware** on `/api/` writes (POST/PUT/PATCH/DELETE) when the request carries
  `Idempotency-Key: <8–120 chars, letters/digits/_.:->`:
  - the first successful (2xx) answer is stored; a retry with the same key and the same method/path returns
    exactly that status and body with `Idempotent-Replay: true` and never touches the service;
  - the same key for another method/path returns 409 with a Russian explanation;
  - non-2xx answers are not stored (the agent can fix the payload and retry);
  - an invalid/missing key is simply ignored, so the browser UI is unaffected;
  - keys older than 7 days are deleted on the next write.
- **UI unchanged:** the browser sends no key, so nothing changes for the agent; only automation opts in.
- **Docs:** README and `docs/N8N_LLM_SCENARIOS.md` explain the header and the replay behaviour.
- Tests: `tests/test_idempotency.py` (8) — key validation, replay without a second service call, key reuse 409,
  client errors not stored, retention cleanup, UTF-8 storage, docs mentions and the migration chain.

Checked on a `check_71` schema (migration applied, downgraded to `0042`, applied again): two POSTs of the same
client with `n8n-client-0001` returned the same client id, one row in `clients` and
`Idempotent-Replay: true` on the second answer; the same key on `/api/tasks` returned 409; an invalid key was
ignored and both requests executed; the backup contained the stored key. Full local run with `PYTHONUTF8=1`:
660 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 72 — Month calendar of tasks (2026-11-19, fork branch `feature/task-calendar`)

The task list showed dates but not the shape of the month; the owner asked for a calendar.

- **Page `/calendar`** (sidebar entry on every page, link from `/tasks`): a Monday-first month grid of open and
  in-progress tasks, today highlighted, overdue tasks red, in-progress tasks marked with an accent stripe, up to
  three per day plus «ещё N». Clicking a task opens its request (or the task list); arrows switch months, «Сегодня»
  returns to the current one.
- **Service `services/task_calendar.py`:** one query for the visible grid (`list_tasks` with
  `due_from`/`due_to`), grouping by due date, Monday-first weeks, only in-month tasks counted in the header.
  A pure `build_month_view` makes the grid testable without a database; an invalid `?month=` falls back to the
  current month.
- **Styles:** scoped `.calendar-page` rules in `app.css` (compact cells on phones); all asset versions were
  bumped to `?v=20261119-11`.
- Tests: `tests/test_task_calendar.py` (7) — month parsing/shifting, Monday-first grid and month boundaries,
  grouping and in-month counting, query range, page rendering and navigation links, sidebar links, styles.

Checked on a `check_72` schema with four tasks (overdue, today, in progress, end of month) plus the automatic
request task: November 2026 showed 5 tasks in 42 cells, the 17th red, the 19th highlighted and the 20th with the
in-progress stripe; «→» opened December and «Сегодня» returned to November; Standard/Obsidian at 1400 and 390 px
had no overflow and no console errors. Full local run with `PYTHONUTF8=1`: 667 passed, 1 environment-only
failure, Ruff and `node --check` clean.

## Step 73 — Two new themes and a readable «Выход» in «Тихом люксе» (2026-11-20, fork branch `feature/new-themes`)

- **«Выход» in «Тихом люксе»:** the exit label used the dark muted colour on the dark sidebar. The footer now
  keeps full opacity and the label uses a warm light `#d8cbb4` (hover stays rose), measured contrast **8.91:1**.
  The same check was applied to the dark themes: their footers use 85% opacity and the sidebar text, with
  measured contrasts of 10.76:1 (Deep Emerald) and 10:1 (Carbon & Electric Blue).
- **Theme 5 — Deep Emerald** (private banking): the owner's pine palette (`#060b09` canvas, `#0f1a16`
  surfaces, `#10b981` emerald action, sand secondary accents) with a subtle emerald glow, emerald navigation,
  a dark label on the mint primary button, emerald-tinted separators and table headers.
- **Theme 6 — Carbon & Electric Blue** (high-tech): cold graphite (`#080a0f` canvas, `#121620` surfaces), cobalt
  `#3b82f6` highlights, white text, a colder glow and a 2px accent strip on task/policy/pipeline cards. The
  primary button uses `#2563eb` so white text reaches **5.17:1** contrast (the pure `#3b82f6` was 3.68:1).
- Both themes are offered in the theme panel on every page (17 templates), are marked as dark in `theme.js`
  (native controls get the dark color scheme), and hide the accent/gradient pickers because their palette is
  fixed. All existing premium rules (`:is(luxe, obsidian, …)`) were extended to cover the new themes; the
  shared dark secondary button and accent strips are reused. Asset versions were bumped to
  `?v=20261120-1` (CSS, theme script).
- Tests: `tests/test_premium_themes.py` was expanded — palettes match the owner's CSS, both new themes appear
  with labels on all pages, text/button contrast is ≥ 4.5:1, the dark color-scheme list includes them, the
  fixed-palette pickers are hidden, the shared dark rules apply and the exit-button contrast rules exist
  (13 tests total).

Verified in Chromium on a `check_73` schema with a client, an external policy and tasks: the theme panel shows
six options; Deep Emerald and Carbon & Electric Blue apply and persist, `color-scheme` becomes `dark`, the exit
button contrast measured 8.91 / 10.76 / 10 with no console errors and no horizontal overflow at 1400 and 390 px.
Full local run with `PYTHONUTF8=1`: 671 passed, 1 environment-only failure, Ruff and `node --check` clean.

## Step 74 — Task rows no longer stick to the block borders (2026-11-20, fork branch `feature/task-spacing`)

The owner saw task titles and action buttons touching the border of the task blocks on the home dashboard.

- **Cause:** `.task-item` used `padding: 12px 0` — no horizontal gutter at all. In Gloss, those rows are drawn
  as their own bordered cards, so the text and buttons sat right on the inner border. The home page also has an
  inline `<style>` block that repeated `padding:12px 0` and therefore overrode the shared stylesheet.
- **Fix:** every task row now has a **14px horizontal gutter** — base `.task-item`, the Gloss card, the summary
  page rows and the task directory (16px); the home inline rule was aligned and the stray `}}` in the
  `search-ui.js` URL was removed. Buttons and text now keep the same 14–16px gap from the edge in all themes
  (small screens wrap the buttons inside the same gutter). Asset version bumped to `?v=20261120-2`.
- Tests: `tests/test_task_spacing.py` (5) — base gutter, Gloss inner card, directory/summary rows, the home
  inline style, and a guard against zero horizontal padding on task rows.

Verified in Chromium on a `check_74` schema with overdue/today/in-progress tasks: all six themes at 1400 and
390 px report `padding-left: 14px`, `padding-right: 14px`, text gap 14–16px and button gap 14–15px, no horizontal
overflow and no console errors. Full local run with `PYTHONUTF8=1`: 675 passed, 1 environment-only migration
failure (the extension e2e test also flaked once and passed on retry), Ruff and `node --check` clean.

## Step 75 — Overdue tasks survive the import; CI calendar fix; docs point at the new fork (2026-11-30, branch `fix/calendar-tests-import-overdue-docs`)

- **Red CI since 2026-11-30.** `tests/test_imports.py::test_run_import_tasks_links_known_client_and_skips_unknown`
  used the hard-coded dates 29–30.11.2026. Without a start column the import set the start date to today, so from
  30 November the row failed with «срок раньше даты начала» and `created` stayed 0. The test now builds its dates
  from `date.today()`. Other tests with future dates were checked: services take `today` as a parameter and the
  tests pass it explicitly.
- **Owner's decision:** tasks with a past due date must be imported. `_task_values` now uses the due date itself
  as the start date when the file has no start column and the due date is in the past; such tasks are created
  as overdue instead of going to `errors`. Future tasks keep today as the start. No migration.
- Tests: the fixed test plus `test_run_import_tasks_keeps_overdue_task_as_overdue`. README explains the rule.
- Docs: `docs/SESSION_START.md` and `docs/FORK_NOTES.md` now name the new folder and repository
  (`D:\AutoInsurer\auto-insurer-zcode`, `evg1394/auto-insurer-zcode`), the real revision (0043) and test counts;
  the fixed migration test is no longer listed as failing. `docs/N8N_LLM_SCENARIOS.md` no longer calls the
  idempotency keys missing and marks the scenario routes that do not exist yet. `docs/WISHLIST.md` drops items
  that are done.
- Full local run with `PYTHONUTF8=1`: 670 passed, 4 skipped, Ruff and `node --check` clean.

## Step 76 — Backup archive with the document scans (2026-11-30, branch `feature/backup-with-scans`)

The owner's copies never contained the scans: restoring on another machine meant copying `data/documents`
by hand, and a lost folder meant lost passports and STS.

- **Download.** «Данные» → «Скачать резервную копию» now returns `/api/backup.zip` — one archive with
  `backup.json` (the usual JSON backup plus a `scans` flag), every scan under `scans/<stored_name>` and a
  `manifest.json`. The checkbox «Включить сканы документов» is on by default; clearing it warns in the UI,
  adds the «-noscans» suffix to the file name and records `scans: excluded` in the manifest. The old
  `/api/backup.json` stays for compatibility.
- **Restore.** The restore input accepts .zip (and the old .json). «Проверить» previews an archive through
  `POST /api/backup/archive/preview`; restore goes through `POST /api/backup/archive/restore`: one safety
  copy of the current database first, then the JSON restore, then the scans unpacked into
  `data/documents`. A scan-less archive restores the database and leaves the files on disk untouched.
  Path traversal in archive entries is neutralised (`scans/../../x` stays inside the directory).
  Scans missing from disk at download time are listed in `manifest.json` (`scans_missing`) instead of
  failing the download.
- **Tests.** `tests/test_backup_archive.py` (10): file names, archive structure, the scanless flag, the
  missing-scan manifest, foreign-file rejection and — against a disposable `check_<n>` schema with
  `TEST_DATABASE_URL` (skipped without it) — the lossless round trip (client, document, file record, scan
  bytes and stored name all come back), the scanless restore, and the traversal guard. `tests/test_data_page.py`
  covers the UI wiring and the endpoints. The plain JSON backup keeps its format.
- **Docs.** README explains the archive and the noscans warning; SESSION_START and FORK_NOTES are updated.
- Verified in the running app: the page renders the checkbox and the hidden warning, `/api/backup.zip`
  downloads a valid archive and `?scans=0` returns `backup-2026-11-30-noscans.zip`. Full local run with
  `PYTHONUTF8=1`: 681 passed, 7 skipped, Ruff and `node --check` clean. Not verified: restoring in the
  owner's real database (the tests use disposable schemas only).

## Step 77 — Task hover stays dark in Gloss (2026-12-01, branch `fix/gloss-task-hover`)

The owner reported that in Gloss/Glass hovering a task row turned its background almost white while the
title stayed light — the text disappeared (tasks page, hovered row).

- **Cause.** `task-ui.js` injects `.task-clickable:hover { background:#f6f8fb }` for the light theme. Dark
  themes override it with `background: var(--surface-soft)` in `app.css`, but that selector listed only
  luxe, obsidian, deep-emerald and carbon-blue — gloss was missing, so the injected light rule applied.
- **Fix.** One gloss-scoped override next to the other gloss task-row rules:
  `:root[data-theme="gloss"] .task-clickable:hover/:focus-visible { background: rgba(102,140,255,.1) }`
  (specificity 0-4-0 beats the injected 0-2-0 regardless of order). The 92-wide dark-theme `:is()` selector
  was deliberately left alone: gloss is styled by its own block, and widening all of it is a separate task.
- Asset version bumped to `?v=20261130-1` in all 17 templates and the tests that pin it.
- Tests: `tests/test_premium_themes.py` grew a guard that the gloss hover override exists and the injected
  light rule is still the one being overridden.
- Full local run with `PYTHONUTF8=1`: 682 passed, 7 skipped, Ruff and `node --check` clean. Verified by the
  owner in the running app (hover on «Задачи» reads correctly now).

## Step 78 — n8n feeds: renewal control and overdue escalation (2026-12-01, branch `feature/n8n-renewals-overdue`)

Agreed with the owner as task 4. Both scenarios only read data and never change the CRM.

- **`GET /api/automation/renewals?window=60`** (`services/automation_feeds.py`): the same rows as the
  «Продления» page (buckets 14/30/60), each with `has_renewal_task` / `renewal_task_id`, plus
  `counts`, `total_premium` and the `without_task` list — the policies the workflow should remind about.
  External policies are flagged (`is_external`); dates and money are text.
- **`GET /api/automation/tasks/overdue?days=2`**: open and in-progress tasks overdue by at least `days`
  days, oldest first, with `overdue_days`; `limit` caps the answer (200 by default, max 500).
- Both live behind the existing automation token (`require_automation_token`); parameters are validated
  (1–365, 422 on bad input).
- **Workflows:** `docs/n8n/renewal-control.workflow.json` (09:00) and
  `docs/n8n/overdue-escalation.workflow.json` (10:00): schedule → HTTP request with Header Auth → an «if»
  node that skips empty days → Telegram. Same shape as the daily-summary workflow.
- **Tests:** `tests/test_automation_feeds.py` (9): feed shape and task matching on fakes; SQL status/date
  filters, ordering and limit against a disposable `check_<n>` schema (`TEST_DATABASE_URL`, skipped
  without it); token required; parameter validation; workflows point at the routes.
- **Docs:** README, `docs/N8N_LLM_SCENARIOS.md`, SESSION_START and FORK_NOTES updated.
- Full local run with `PYTHONUTF8=1`: 688 passed, 10 skipped without a database; 694 passed, 4 skipped
  with `TEST_DATABASE_URL`.
- Verified on the owner's real database read-only: the feeds return JSON (3 tasks overdue by 10–12 days,
  no policies in the 60-day window); the endpoints answer 401 without or with a wrong token. Not
  verified: the workflows in a live n8n (the owner's token was not touched, a new one would disable the
  old scenarios) and delivery to Telegram.

## Step 79 — Offline OCR of Russian documents (2026-12-01, branch `feature/ocr-documents`)

Stage 5, agreed with the owner: recognition must run on the agent's own computer, without PyTorch, Paddle,
Tesseract or Poppler, and without sending client data anywhere.

- **Engine** (`services/ocr_engine.py`): RapidOCR + ONNX Runtime. Detection and orientation use the bundled
  PP-OCRv6 small models; recognition uses the Cyrillic PP-OCRv5 mobile model
  (`PaddlePaddle/cyrillic_PP-OCRv5_mobile_rec_onnx`, Apache-2.0) with its character dictionary. All four
  files live in `models/ocr` (18 MB) and ship with the project, so nothing is downloaded at runtime. The
  model directory is the `AUTO_INSURER_OCR_MODEL_DIR` setting (default `models/ocr`), the whole feature
  can be switched off with `AUTO_INSURER_OCR_ENABLED=false`.
- **One instance**: a thread-safe lazy singleton, warmed up once in the FastAPI lifespan; the recognition
  call itself is serialised with a lock (one ONNX session is not built for parallel calls). The API runs it
  through `asyncio.to_thread`, so the event loop keeps serving pages.
- **Preprocessing**: bytes (JPG/PNG/WebP) are decoded with OpenCV, the long side is limited to 1600 px with
  `INTER_AREA`; empty, oversized (20 MB) and unreadable files give Russian messages.
- **Parsers** (`services/ocr_documents/`): type detection by weighted keywords; passport with MRZ (ICAO 9303
  weights, check digits for the document number, birth and expiry dates — the MRZ is trusted only when all
  its check digits agree) plus the printed page (who issued, issue date, subdivision code); driving licence,
  СТС and ПТС by keywords, relative positions and patterns; VIN/plate/series normalisation for the usual
  Cyrillic–Latin and 0/O confusions.
- **API**: `GET /api/ocr/status` (enabled, models present) and `POST /api/ocr/document` (raw image body)
  returning the document type, every field with its own confidence and source, the recognised text and all
  blocks with boxes and scores; 400 on a bad image, 503 when the feature or its models are missing.
- **UI**: «Документы» → «Распознать документ»: choose a photo, «Распознать», see the type, the confidence,
  the fields (doubtful values marked «?») with «Копировать», the notes and the raw text. Nothing is saved
  automatically — the agent copies values into the client card.
- **Dependencies**: optional extra `.[ocr]` (rapidocr, onnxruntime, opencv-python-headless, numpy) and
  `.[ocr-gpu]` (onnxruntime-directml for a discrete GPU on Windows). CI installs `.[dev,ocr]`.
- **Tests** (30): ICAO check-digit examples and a broken-MRZ case, line grouping, normalisation, detection
  and all four parsers on hand-built blocks; image decoding, the 1600 px limit, the singleton, a real
  Cyrillic recognition of a rendered passport; the HTTP layer (status, upload, 400/413/503, a check that
  recognition runs off the event loop).
- **Measured on this PC (CPU)**: 4.6–5.2 s per rendered page in-process, 10.4 s for the first HTTP request
  right after start-up (model warm-up) — acceptable for a one-off scan, reported honestly to the owner.
- Not verified: real photographs (only rendered synthetic documents), MRZ of a real passport, PDF input and
  a discrete GPU (DirectML is documented but not installed here).

## Step 80 — OCR on a real photographed passport (2026-12-01, branch `fix/ocr-real-passport`)

The owner photographed his own passport; the recognised text showed what the synthetic tests could not.

- **MRZ with mixed alphabets.** The Cyrillic model returns «PNРУСGРОМOВ<<EVGЕНIҚ<…»: lookalike Cyrillic
  letters inside the machine-readable line. `normalize_mrz_line` now replaces them with their Latin twins,
  turns anything else into «<» and trims the 44-character width, so the line is found at all.
- **Honest reliability.** The first version counted a failed number check as «no check» and reported
  «2 из 2» while the MRZ was useless. `MrzResult` now tracks `number_verified`, `birth_verified` and
  `names_valid` separately; `reliable` needs all three plus every check digit. Names are taken from the MRZ
  only when they read as pure Latin letters (otherwise from the page); the verified birth date and sex still
  come from the MRZ even when the rest is doubtful.
- **Series and number.** A 9-digit reading means a character was lost: the values are shown with confidence
  0.35 (the UI marks them «?») and a note asks to check them, instead of an empty field or a false claim.
- **Names on the page.** «Отчество ЕВГЕНЬЕВИЧ» arrives as one line with its label; the parser now takes the
  value after the label and assembles the three name lines, skipping the issuing department.
- **Issuing department.** «ГУ МВД РОССИИ ПО МОСКОВСКОЙ» and «ОБЛАСТИ» are joined into one value.
- Tests: four new ones — Cyrillic lookalikes in an MRZ line, the 9-digit number (shown, low confidence,
  note), a label with its value on one line, and the department with its continuation.
- On the owner's photo: type detected, names ГРОМОВ / ЕВГЕНИЙ / ЕВГЕНЬЕВИЧ, birth date 10.03.1975, sex М,
  issue date 02.04.2020, department code 500-084, issuer «ГУ МВД РОССИИ ПО МОСКОВСКОЙ ОБЛАСТИ»; the series
  and number were read imperfectly by the model (4616 / 28997 instead of 4619 / 628997) and are flagged for
  manual checking — no amount of parsing can restore digits the recogniser confused.
- Full local run with `PYTHONUTF8=1`: 722 passed, 10 skipped; OCR suite: 34 passed.

## Step 81 — Second pass for vertical numbers (2026-12-01, branch `fix/ocr-real-passport`)

On the owner's passport the series and number are printed vertically along the top edge, so the detector
never sees them; the MRZ, read imperfectly, was the only source and it was wrong.

- **Retry.** `recognize_document` runs the page once and, when no printed number, series or VIN was found,
  once more rotated 90° left (counter-clockwise). On the owner's photo this finds «46», «19», «628997» and
  the whole «46 19 628997» line. MRZ blocks are ignored when deciding whether to retry — their digit runs
  are not the printed number.
- **No block mixing.** The passes have different coordinate systems, so each is parsed on its own; a
  questionable type in the rotated pass reuses the type detected in the first one (`force_type`). The
  parsed fields are merged by confidence, and for text a longer value that extends the other wins on a
  near tie (so «…ПО МОСКОВСКОЙ ОБЛАСТИ» beats a truncated «…ПО МОСКОВСКОЙ»). A warning about an incomplete
  number is dropped when the number is found in the other pass.
- **Cleaner issuer.** A department line merged with the next caption by the line grouper is cut at the
  first caption word («Код», «Дата», «Муж»…) or a Latin word.
- **API.** `/api/ocr/document` returns `passes` and marks every block with `pass: 1|2`; the text is the
  concatenation of both passes.
- **Cost.** A doubtful page now takes two inferences: 15 s on this PC instead of ~8 s. Pages where a number
  is found immediately stay at one pass.
- Tests: two more — the retry decision ignoring MRZ blocks, and the merge (rotated pass supplies series and
  number; longer text wins; a clearly better value still wins).
- On the owner's photo the result is now complete: ГРОМОВ / ЕВГЕНИЙ / ЕВГЕНЬЕВИЧ, 4619 / 628997,
  10.03.1975, М, ГУ МВД РОССИИ ПО МОСКОВСКОЙ ОБЛАСТИ, 02.04.2020, 500-084.
- Full local run with `PYTHONUTF8=1`: 724 passed, 10 skipped.

## Step 82 — Fast start and a faster retry (2026-12-01, branch `fix/ocr-startup-speed`)

The owner reported two things after the OCR release.

- **«Не удалось получить доступ к сайту» on start.** `main.py` opened the browser after a fixed 0.8 s,
  while the server needed longer (imports, migrations, model loading). It now polls the port with
  `socket.create_connection` for up to 60 s and opens the browser only when the server answers; if the
  server never starts, no tab is opened.
- **Model loading blocked the start.** The lifespan awaited the OCR warm-up, so every page waited for
  ONNX. It now runs as a background task (`_ocr_warmup_task`); the first recognition itself still waits for
  the engine, and a missing `.[ocr]` extra still never stops the CRM.
- **A warning in the console.** A blank warm-up image made RapidOCR log «The text detection result is
  empty». The library logger is muted to ERROR for the warm-up only.
- **The rotated retry was slow.** It only looks for large printed numbers, so it now runs on a copy with a
  1000-pixel long side: 4.8 s instead of 8.5 s on the owner's photo with the same result.
- **A stale note.** When the number was found in the second pass, the «MRZ» and «неполно» warnings stayed;
  they are now dropped once the series is known with confidence ≥ 0.6.
- Tests: `tests/test_startup.py` — the browser opens when the port listens and never when it does not, and
  the warm-up runs quietly.
- Measured here: the API answers about 7 s after launch on a loaded 4-core machine (the only Python
  process that matters is the CRM itself), and the browser opens right after that instead of too early.
- Full local run with `PYTHONUTF8=1`: 727 passed, 10 skipped.

## Step 83 — Recognition in the client card (2026-12-02, branch `feature/ocr-into-client-card`)

The owner's point: recognising on a separate page and copying ten values by hand is not a workflow, and the
result vanished as soon as he walked to a client card and back.

- **The card recognises.** The «Документы» block of `/clients/<id>` now has «Выбрать фото документа» and
  «Распознать». The recognised fields, notes and raw text appear right there.
- **It writes, because the card is the client's.** Buttons per document type:
  «Записать паспорт в карточку» — a `PUT /api/clients/<id>` built from the client as currently stored with
  the recognised fields on top, so contacts, comment and other data survive (a `PUT` replaces every field);
  «Добавить ВУ клиенту» — `POST /api/clients/<id>/driver-licenses` (number and issue date are required,
  otherwise a readable message); «Добавить как документ + скан» for СТС/ПТС and «Только прикрепить скан»
  — a client document plus the file through the existing upload route.
- **Nothing is written silently:** the fields are shown first, the agent presses the button.
- **The result no longer disappears** on `/documents`: it is kept in `sessionStorage` under
  `auto-insurer-ocr-result` and restored when the page is opened again; a new recognition replaces it.
- **A layout bug fixed on the way:** the result panels had been placed outside the `data-client-ocr`
  container, so the script found `null` and the button hung on «Распознаём…». They are inside now, and the
  script exits quietly if a panel is missing.
- Verified in the browser on a disposable `check_83` schema with the owner's passport photo: the card
  recognised it, «Записать паспорт в карточку» produced ГРОМОВ / ЕВГЕНИЙ / ЕВГЕНЬЕВИЧ, 4619 / 628997,
  1975-03-10, male, issuer and code; «Только прикрепить скан» added «Скан: Паспорт РФ 628997»; on
  `/documents` the result survived a round trip to the card and back.
- Tests: `tests/test_client_ocr.py` — the block markup (panels inside the container), the script's write
  paths, the `sessionStorage` key, the passport save keeping contacts and comment (real PostgreSQL schema),
  and that `/api/ocr/document` is reachable without the automation token.
- Full local run with `PYTHONUTF8=1`: 731 passed, 11 skipped (the new database test skips without
  `TEST_DATABASE_URL`; 732 pass with it).

## Step 84 — Header of the client card lines up with the content (2026-12-02, branch `fix/client-header-padding`)

The owner noticed the sticky header of `/clients/<id>` had no side margins: the name, contacts and buttons
touched the edges while the cards below kept the page padding.

- **Cause:** `.client360-header` had `padding: 14px 0 16px`, and its `background: var(--bg)` also covered
  the `.main-content` padding, so the content started at the very edge.
- **Fix:** the page padding is now a variable (`--content-pad`: 34px, 24px below 1050px, the gloss clamp
  in that theme). The header keeps a full-width background with `margin: 0 calc(-1 * var(--content-pad))`
  and `padding: 14px var(--content-pad) 16px`, so its text lines up with the cards and the strip still
  reaches both edges.
- Checked in the browser at 1280 px in Standard and Gloss: the title and the first card start at the same
  x (264/268 px), no horizontal overflow.
- Asset version bumped to `?v=20261202-1` in all 17 templates and the tests that pin it.
- Test: `tests/test_client_360.py::test_header_keeps_the_page_margins`.
- Full local run with `PYTHONUTF8=1`: 732 passed, 11 skipped.

## Step 85 — No more empty hole on «Сводка дня» (2026-12-02, branch `fix/summary-empty-gap`)

The owner pointed at a large blank area under «На сегодня» on `/summary`.

- **Cause:** four cards were laid out as two independent grids with `align-items: start`. A short card
  («На сегодня») left a hole in its row while the tall card beside it ran on, and the next pair started
  far below.
- **Fix:** the four cards now live in two vertical stacks inside one grid: left — «Просрочено» and
  «Заявки без движения» (the long lists), right — «На сегодня» and «Продления 60/30/14» (the short ones).
  Cards inside a stack follow each other with a fixed 18 px gap, so nothing gaps in the middle of the page;
  the only empty space left is below a shorter column, which reads as normal page end.
- Narrow screens keep a single column (`grid-template-columns: 1fr`).
- Checked in the browser: card to card gap is exactly 18 px in both columns; long and short pairs no longer
  leave a hole; the metrics row is untouched.
- CSS version bumped to `?v=20261202-3` in all 17 templates and the tests that pin it.
- Test: `tests/test_daily_summary.py::test_summary_cards_sit_in_two_tight_columns` (order of the cards and
  the stack rules).
- Full local run with `PYTHONUTF8=1`: 733 passed, 11 skipped.

## Step 86 — Snapshot version retry (2026-12-02, branch `feature/snapshot-version-retry`)

Two concurrent saves of one request used to compute the same next snapshot version, and the second one
failed on the unique `(request_id, version)` constraint with an error instead of saving. The request form
appends a snapshot on every save, so a double click or a retried orchestrator call could hit it.

- **Retry.** `_insert_request_snapshot` (new, `services/requests.py`) reads the latest version, inserts,
  commits, and on `IntegrityError` rolls back, re-reads the version and retries — up to
  `SNAPSHOT_VERSION_RETRIES = 3` attempts. A persistent conflict still surfaces as `IntegrityError`.
- **No re-reads of client data.** The version lookup moved into `_next_snapshot_version`;
  `create_request_snapshot` builds the payload once (it does not depend on the version) and then appends
  through the retry helper.
- Tests: `tests/test_request_snapshots.py` — a first-conflict retry lands on the next free version; a
  persistent conflict gives up after the last attempt. The structural assertion was retargeted at the
  moved `(latest or 0) + 1`.
- Not verified: a real concurrent race on PostgreSQL (the unit test uses a fake session). PostgreSQL's
  default READ COMMITTED is what lets the re-read see the winner; that is the isolation the app already
  uses.
- Full local run with `PYTHONUTF8=1`: 735 passed, 11 skipped.

## Step 87 — OCR on real СТС, ПТС and ВУ photos (2026-12-02, branch `feature/ocr-real-documents`)

The owner sent photos of a real СТС (front and back), a ПТС (a two-page spread) and a ВУ (front and back).
The first run had clear defects: the СТС front was detected as a ПТС, its number was the ПТС reference,
its «owner» was the header, the VIN lost its leading «Z», the ВУ expiry repeated the issue date and the
birth date was missing.

- **Detection.** СТС and ПТС share the vehicle captions («мощность», «экологический класс», «шасси»,
  «кузов»), so on the real СТС those words outweighed the header. The header now weighs more and the
  shared captions less; the back page is recognised by «СОБСТВЕННИК (ВЛАДЕЛЕЦ)», and a ПТС by
  «ПАСПОРТ ТРАНС…» even when the recogniser garbles «ТРАНСПОРТНОГО».
- **VIN.** «Z» is a legal VIN letter, so the Z→2 mapping is gone: `Z8TVABHVAJM002756` is now correct. A
  VIN must be a whole 17-character block in capitals, so a longer engine number and a garbled «Кузов»
  line no longer pass as a VIN (better «VIN не найден» than a wrong number).
- **СТС.** The number accepts «№» («99 09 № 176362»), the ПТС reference line («Паспорт ТС серия …») is
  skipped, and the owner comes from the capitalised lines under «Собственник (владелец)», skipping the
  Latin transliteration between them.
- **ВУ.** «4a»/«4b» are matched case-insensitively and the date is taken after the label (or on the next
  line), so expiry is 03.10.2029 instead of the issue date. The birth date comes from field «3.», the
  issuer loses a stray «)», and categories are collected from separate «B», «B1»… blocks.
- **ПТС.** The series allows the OCR «0» for «О» («40 0X 243511» → 40ОХ / 243511).
- **Honest limits.** The ПТС spread is read poorly (confidence 0.68): the VIN is not found and the note
  asks for a better photo. The ВУ back (the category table) is not recognised as a separate document, and
  the ВУ front's name lines are too garbled, so a note asks to type the name.
- On the owner's photos after the fixes: СТС front — 9909 / 176362, VIN Z8TVABHVAJM002756, plate
  Х836ТР102, «ПЕЖО TRAVELLER», 2018; СТС back — 9909 / 176362 and ВАЛИАХМЕТОВ РАДИК РАМИЛЕВИЧ; ВУ —
  9912548751, 21.07.1981, 03.10.2019 / 03.10.2029, ГИБДД0275, B / B1 / C / C1; ПТС — 40ОХ / 243511, 2018.
- Tests: 11 new in `tests/test_ocr_documents.py`.
- Full local run with `PYTHONUTF8=1`: 746 passed, 11 skipped.

## Step 88 — ВУ back page: category experience and the field 14 rule (2026-12-02, branch `feature/vu-back-categories`)

The owner described how the back of a Russian driving licence is read: when column 10 (the start of
experience) is empty and column 11 in the same row has a date, the start is 31 December of the year printed
in field 14. On the owner's licence that gives category C and C1 «с 31.12.1999», while B and B1 keep their
printed 22.10.1999.

- **The back page is a document.** Detection now recognises it by the table header «10. 11. 12.».
- **Table parse.** `driver_license._category_table` finds the three column headers by x, the category rows
  by their codes, and attaches each date to its row by y (tolerance from the row spacing). Field 14 is read
  from «14.1999» or from a separate year next to «14.». The rule fills a missing column 10 with
  31.12.<year>; a printed start date always wins. Restrictions from column 12 are kept too.
- **API shape.** The result carries `category_dates`: category, experience start, expiry, restrictions. A
  note names the categories that got the fallback.
- **The card uses it.** The client card merges the front and back of one licence (one has the issue date,
  the other the table), shows «Стаж B/C…» rows, and «Добавить ВУ клиенту» now sends the 4-digit series and
  6-digit number split from the 10-digit number plus the A/B/C/D category dates. The «Документы» page shows
  the same category rows.
- Tests: the back is detected as a licence; B/B1 keep 22.10.1999; C/C1 get 31.12.1999; the parsed result
  carries the dates; the card script splits the number and sends categories; asset versions bumped.
- Full local run with `PYTHONUTF8=1`: 752 passed, 11 skipped.

## Step 89 — Task kanban (2026-12-02, branch `feature/task-kanban`)

The owner asked for a kanban board of tasks; it had been on the wishlist since the calendar step. The list
stays the default; a «Канбан» link in the toolbar opens `/tasks?view=kanban`.

- **Board.** `task_board` groups the same notebook into «Новые», «В работе» and «Выполнено». The columns are
  the status filter, so the status select is hidden in this view; search, period and type still apply and
  are kept in the list/kanban switch links.
- **Cards.** The same card as the list (client/request links, dates, overdue pill) plus the buttons for its
  status: «Взять в работу»/«Отменить» for new, «Завершить»/«Отменить» for in progress. A click still opens
  the task dialog through `task-ui.js`.
- **Drag and drop.** `tasks-board.js` lets the agent drag a card to the next column: «Новые» → «В работе»
  calls `/start`, «В работе» → «Выполнено» calls `/complete`. Anything else is refused with a hint. A task
  whose dates were edited by hand and needs a repeat decision opens its dialog instead of completing.
  Touch screens use the buttons.
- **Styles.** A `.task-board` block in `app.css` (CSS variables, one column below 1000 px); the `app.css`
  version moved to `20261202-4` in all templates and the tests that pin it.
- Tests: board grouping and the column-status contract; the rendered board (columns, draggable cards,
  hidden status filter, switch); the drag script's endpoints; the asset versions.
- Full local run with `PYTHONUTF8=1`: 756 passed, 11 skipped.
- Not verified: a real browser at 1400/390 px — the markup is covered by the render test, but the drag
  itself needs a browser.

## Step 90 — PC-first layout rule (2026-12-02, branch `docs/pc-first-layout`)

The owner asked why mobile and tablet widths are still checked when the CRM only runs locally on his Windows
PC. He is right: the app is served on `127.0.0.1` and has no authentication, so a phone or tablet cannot open
it, and the 390 px requirement was legacy from the reference-driven design.

- `AGENT.md` rule 8 now asks for a 1400 px check and a narrow PC window (~1000–1100 px); 390 px is gone.
- `docs/REDESIGN_PLAN.md`, `docs/FORK_BRIEF.md`, `README.md` and `docs/WISHLIST.md` say the same: PC first;
  phone and tablet are not targets.
- Existing responsive CSS stays as it is (it also helps a narrow desktop window), but it is no longer a
  required check for new work and no new mobile-only work is planned.
- Full local run with `PYTHONUTF8=1`: 756 passed, 11 skipped (docs-only change).

## Step 91 — Gantt planning view (2026-12-02, branch `feature/task-gantt`)

The Gantt chart came back from the original repo's issue #2 (step 90 restored it to the wishlist). This is
the first slice: a planning timeline next to the list and the kanban, with no chart library.

- **View.** `/tasks?view=gantt` with the «Список / Канбан / Гант» switch; the search and type filters are
  kept, the period filter is not used (the timeline has its own window).
- **Scale and window.** «Дни» — 21 days; «Недели» — 12 weeks; «Месяцы» — 6 months. The window starts three
  days before today (day), two weeks before this week (week) or on the first day of the previous month
  (month); «Раньше / Позже» move by a whole window, «Сегодня» resets it.
- **Bars.** A server-rendered table: the first column is the task (a click opens the existing task dialog),
  then one cell per bucket. A bar is a `colspan` cell from the clamped start to the clamped due date, so
  there is no chart library and no inline positioning. Tones: open (accent), in progress (blue), overdue
  (burgundy), completed (green, faded); the current day/week/month header is highlighted.
- **Data.** `task_gantt` reuses `list_tasks` (open, in progress, completed), keeps only tasks that overlap
  the window, clamps the bars and sorts them by start date.
- Tests: window/bars/navigation on the week and month scales, tasks outside the window, the rendered
  timeline, the click script, the asset versions.
- Full local run with `PYTHONUTF8=1`: 760 passed, 11 skipped.
- Not verified: a real browser at 1400 px and a narrow PC window — the markup is covered by the render
  test, but the horizontal scroll and the tones should be checked on the owner's screen.

## Step 92 — Interactive Gantt: actions, dragging and statuses (2026-12-02, branch `feature/task-gantt-actions`)

The owner asked to work with the Gantt, not just look at it: a status menu on a click, dragging the bar and
its edges to change dates, dates on the bar, in-progress bars that keep growing, and a
«Все / Закрытые / В работе / Открытые» filter.

- **Status menu.** A click on a bar opens a small menu: «Начать» (open), «Завершить» (in progress),
  «Отменить», «Открыть задачу». It uses the existing `/start`, `/complete`, `/dismiss` endpoints; a task
  whose schedule was edited by hand and needs a repeat decision opens its dialog as before.
- **Drag.** The whole bar moves by whole columns; the left and right edges change only the start or the due
  date. The step is a day on the day scale, a week on the week scale and a month on the month scale (with
  day clamping). Dates go to a new `PATCH /api/tasks/{id}/schedule`, which changes only the dates and marks
  the schedule as manually edited; the page reloads with the new bars.
- **Dates on the bar.** «16.11–06.12 · Задача», ellipsised when the bar is narrow, so a wider bar shows
  more of the text.
- **In progress keeps growing.** A task in progress whose due date has passed is drawn up to today (the
  overrun part is hatched), so it grows every day until it is completed. The planned due date itself is not
  rewritten.
- **Filter.** «Все / Закрытые / В работе / Открытые» on the Gantt; a cancelled bar is grey.
- **API.** `TaskScheduleUpdate` and `PATCH /api/tasks/{id}/schedule`; `reschedule_task` validates the order.
- Tests: the in-progress stretch, the status filter, reschedule, the rendered menu/attributes, the script.
- Full local run with `PYTHONUTF8=1`: 764 passed, 11 skipped.
- Not verified: a real browser — the drag needs a mouse; the owner should try it at 1400 px and a narrow PC
  window.

## Step 93 — The Gantt menu no longer closes itself (2026-12-02, branch `fix/gantt-menu-close`)

The owner reported that a click on a Gantt bar showed no menu, while dragging worked. The menu was opened on
`pointerup`, but the browser fires a `click` right after the same gesture; that click reached the
outside-click handler and closed the menu at once.

- The outside-click handler now ignores the click that belongs to the opening gesture: a target inside
  `.gantt-bar` and a 500 ms grace window right after opening are not treated as "outside".
- `tasks-gantt.js` cache version moved to `20261202-7` (step 92 changed the file without a version bump).
- Full local run with `PYTHONUTF8=1`: 764 passed, 11 skipped.
- Not verified: a real browser; the owner should hard-refresh (Ctrl+F5) and retry the click.

## Step 94 — The task dialog shows the real status (2026-12-02, branch `fix/task-status-label`)

The owner noticed that the Gantt filter offered «Открытые» and «В работе», but the task dialog called both
«Открытая задача»: the subtitle mapped only completed and cancelled.

- The subtitle now maps all four statuses: open → «Открытая задача», in progress → «Задача в работе»,
  completed → «Задача выполнена», cancelled → «Задача снята».
- `task-ui.js` is injected by `render_with_task_ui`; it now carries `?v=20261202-8` there and in the two
  templates that include it explicitly, so the browser cannot keep the old file.
- Full local run with `PYTHONUTF8=1`: 766 passed, 11 skipped.
- Not verified: the real browser (Ctrl+F5 is needed).

## Step 95 — Gantt dragging steps by one day (2026-12-02, branch `feature/gantt-day-step`)

The owner asked that dragging a bar or its edges change the dates by one day regardless of the scale
(days / weeks / months). A column-based bar could only change by a whole week or month.

- **Day-precise geometry.** The Gantt body is no longer a table of bucket cells: the header is a flex row of
  buckets (their widths follow the number of days in each), and every row has a track where the bar is
  placed with a percentage left/width from `data-start-day` / `data-span-days` over `total-days`. A bar can
  therefore start and end on any day inside a week or a month.
- **One-day drag.** The delta is `round(dx / dayWidth)`, where `dayWidth` is the track width divided by the
  number of days in the window. The whole bar moves by days; the edges add or remove days; the hint and the
  saved dates are day-precise on every scale.
- **Server.** `GanttBucket(label, days, today)`, `GanttBoard.total_days`, and bars measured in days instead
  of buckets; the bucket containing today is flagged for the accent.
- Tests: week/month windows and total days, day-based bar spans, the in-progress stretch in days, the
  rendered track/attributes, the script's day-step markers.
- Full local run with `PYTHONUTF8=1`: 766 passed, 11 skipped.
- Not verified: a real browser; the owner should try dragging on all three scales.

## Step 96 — Gantt header: border and left-aligned dates (2026-12-02, branch `fix/gantt-header-dates`)

The owner pointed at the header: the first date cell had no left border (a `:first-child` rule removed it) and
every date label was centred, while he wants the date at the left edge of its cell.

- Removed the `:first-child` border reset, so the timeline starts with a visible divider after «Задача».
- Header dates are left-aligned with a small left padding (`8px 2px 8px 6px`).
- `app.css` version moved to `20261202-9` in all templates and the tests that pin it.
- Full local run with `PYTHONUTF8=1`: 767 passed, 11 skipped.
- Not verified: a real browser.

## Step 97 — Task dependencies on the Gantt (2026-12-03, branch `feature/task-dependencies`)

The owner asked for Gantt dependencies. This is the first version: finish-to-start links between tasks.

- **Model.** New table `task_dependencies` (migration `0044_task_dependencies`): `task_id` → `depends_on_id`,
  a unique pair, a check against self-links, both foreign keys cascade. The `TaskDependency` model.
- **Rules.** A successor may start on the predecessor's due date but not earlier. Creating a link or moving
  a task pushes the active successors (and their successors) forward, keeping each duration; closed tasks
  are not moved. Cycles and self-links are rejected with a Russian message.
- **API.** `GET /api/tasks/{id}/dependencies` returns «зависит от» and «от неё зависят»;
  `PUT /api/tasks/{id}/dependencies` replaces the predecessor list; `PATCH /schedule` and the full task
  edit propagate the shift.
- **Gantt.** The board returns `links`; the template renders an SVG overlay and hidden link data. The
  «Связать» button toggles link mode: click the predecessor, then the dependent task; the same pair again
  removes the link. Arrows are redrawn on resize.
- **Tests.** Model/migration (including offline SQL), cycle detection, transitive shifting, closed tasks,
  link pairs, the Gantt links and the link-mode markup.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser and a real PostgreSQL migration. The owner must run `alembic upgrade head`
  (or just restart `start-crm.cmd`) before using the feature.

## Step 98 — The Gantt link mode now works and shows hints (2026-12-03, branch `fix/gantt-link-mode`)

The owner reported that «Связать» followed by a bar click did nothing. The button and the hint sit above the
`.gantt` element, but the script looked for them inside it, so no listener was attached and the hint could
not change.

- `tasks-gantt.js` now finds `[data-gantt-link]` and `[data-gantt-hint]` on the document.
- The hint follows the mode: «Выберите задачу предшественника.» after the button, «Выберите зависимую
  задачу.» after the first bar.
- The bar menu has its own «Связать» item: it makes that bar the predecessor and waits for the dependent
  click, with the same hint.
- `tasks-gantt.js` version moved to `20261202-12`.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser.

## Step 99 — The bar menu shows «Связать» or «Отменить связь» (2026-12-03, branch `feature/gantt-unlink-menu`)

The owner asked that a bar that already has a link show «Отменить связь» instead of «Связать». The menu now
reads the task's dependencies before building: no links → «Связать»; one link → «Отменить связь»; several
links → one «Отменить связь: <title>» per counterpart. Links are counted in both directions (this task
depends on another, or another depends on this task), so the item works on either end of the arrow.

- `openMenu` fetches `/api/tasks/{id}/dependencies`, with a token so a closed menu does not reopen later.
- Removal uses the existing PUT: for a predecessor it rewrites this task's list; for a dependent it rewrites
  the dependent's list.
- `tasks-gantt.js` version moved to `20261202-13`.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser.

## Step 100 — Gantt arrows run above the bars (2026-12-03, branch `fix/gantt-arrow-route`)

The owner's screenshot showed the dependency arrow crossing the task text on the target bar. The path now
leaves the predecessor's right edge, rises to the gap just above the target bar, runs horizontally there and
drops into the bar's top edge — so the line never covers the text.

- `tasks-gantt.js` version moved to `20261202-14`.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser.

## Step 101 — Gantt arrows enter the left edge (2026-12-03, branch `fix/gantt-arrow-entry`)

The owner liked the «above the bar» route and asked the arrow to enter the target's left edge at the centre,
mirroring its exit from the predecessor's right edge. The path now runs above the bar, drops just left of it
and enters the left edge at the vertical centre; the arrowhead points right.

- `tasks-gantt.js` version moved to `20261202-15`.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser.

## Step 102 — Gantt links are plain lines (2026-12-03, branch `fix/gantt-plain-link`)

The owner asked to drop the arrowhead: the start and end of a link are already clear from the bars. The
marker and `marker-end` are gone; the routed line (above the bar, into the left edge) stays.

- `tasks-gantt.js` version moved to `20261202-16`; `app.css` to `20261202-11`.
- Full local run with `PYTHONUTF8=1`: 776 passed, 11 skipped.
- Not verified: a real browser.

## Step 103 — Removed the legacy PySide6 UI and the browser extension (2026-12-03, branch `chore/remove-legacy-ui-and-extension`)

The owner decided the legacy desktop window and the browser extension are dead weight: the extension needed a
per-site adapter for every aggregator (a lot of support for little value), and integrations will be built
against insurer APIs later, when keys and documentation exist. Authentication stays deferred.

- Deleted `src/auto_insurer/ui.py`, the `ui` extra (PySide6) in `pyproject.toml`, its Ruff exception and the
  CI mention.
- Deleted `extension/`, `services/browser_extension.py`, the `browser_extension` provider, the
  `/api/extension/*` routes, `ExtensionResultsIn` and the extension tests (API, package, e2e, Node harnesses).
- The integrations token route now serves only the `automation` provider.
- Updated `AGENT.md`, `TECH_STACK.md`, `docs/AGENT_HANDOFF.md`, `docs/FORK_BRIEF.md`, `docs/WISHLIST.md`,
  `docs/SESSION_START.md` and `docs/FORK_NOTES.md`; deleted `docs/BROWSER_ASSISTANT_DESIGN.md`.
- Tests: 750 passed, 7 skipped (PostgreSQL round trips); Ruff and `node --check` clean.
- Not verified: a real browser (no UI changes).

## Step 104 — One explicit `task-ui.js` include per page (2026-12-03, branch `fix/task-ui-single-load`)

`render_with_task_ui` injected `task-ui.js` after `</body>`, while `clients.html` (and `request_page.html`)
also included it explicitly. On `/clients` the script ran twice, and the injected copy had no stable version.
The helper is now a plain `render_page` (shutdown token only), and every page that needs the task dialog
includes `task-ui.js?v=20261202-8` itself: index, clients, pipeline, tasks (request_page already did).

- Tests: the version is pinned in all five templates, and `web.py` no longer injects the script.
- Full local run with `PYTHONUTF8=1`: 750 passed, 7 skipped.

## Step 105 — Client trash and restore (2026-12-03, branch `feature/trash-clients`)

The audit found that «Удалить карточку» only hides a client (`archived_at`) with no way back: the data stayed
in the database but disappeared from the working list forever. This is the first slice of the trash.

- `list_archived_clients` and `restore_client` in `services/clients.py`; `GET /api/trash/clients` returns
  id, name, phone and the hide date; `POST /api/clients/{id}/restore` clears `archived_at`.
- The «Данные» page has a «Корзина» card: hidden clients with «Восстановить»; `data.js` loads it without
  `innerHTML` and shows a page message after restoring.
- The delete confirmation now says where to restore the card.
- Tests: the archive filter, restore, the routes, the page card and the script.
- Full local run with `PYTHONUTF8=1`: 755 passed, 7 skipped.
- Not verified: a real browser.

## Step 106 — Trash for tasks and policies (2026-12-03, branch `feature/trash-items`)

The client trash (step 105) covered hidden cards; tasks and policies were still hard-deleted. They now go to
the trash too, with a restore and a permanent purge.

- Migration `0045_deleted_items` + `DeletedItem`: entity_type, entity_id, title, payload JSONB, deleted_at.
- `services/trash.py` serialises a task or policy into a JSON-safe payload before deletion, lists the trash,
  restores a row (missing task links become NULL; a policy without its client is refused) and purges a
  trash row. Hooks in `delete_task` and `delete_policy`.
- API: `GET /api/trash/items`, `POST /api/trash/items/{id}/restore`, `DELETE /api/trash/items/{id}`.
- The «Данные» page has a second «Корзина» card: deleted tasks/policies with «Восстановить» and «Удалить
  навсегда» (with a confirmation).
- Tests: payload serialisation, restore/purge, the delete hook, the migration (offline SQL), the page/script.
- Full local run with `PYTHONUTF8=1`: 765 passed, 7 skipped.
- Not verified: a real browser and the real migration; restart `start-crm.cmd` applies `0045`.

## Step 107 — «Создать заявку» from the client card with a prefilled form (2026-12-03, branch `feature/request-autofill`)

The request form already pulled the client as policyholder, owner and driver, their insurance contacts,
vehicles and the saved current/previous driver licence — but the client 360 card had no way in. The card now
has a primary «Создать заявку» action that opens `/clients?newRequest=1&clientId=…` and the modal pre-fills
everything. When the client has exactly one vehicle it is selected automatically (the list was loaded but
nothing was checked).

- `client_360.html`: quick action; `request-ui.js`: single-vehicle preselection, version `20261202-5`.
- Tests: the link, the URL handler, the driver/contacts/vehicle prefill and the single-car selection.
- Full local run with `PYTHONUTF8=1`: 766 passed, 7 skipped.
- Not verified: a real browser.

## Step 108 — Browser reminders for overdue tasks and renewals (2026-12-03, branch `feature/browser-reminders`)

The sidebar now has a «Напоминания» button (created by `reminders.js`, so the sidebar markup is not
duplicated in 17 templates). A click asks for the browser notification permission; when enabled, the page
polls `GET /api/reminders` every five minutes and shows one notification per new category: overdue tasks and
policies ending within 14 days. Shown ids live in `localStorage`, so a reload does not repeat them. The feed
reuses «Сводка дня».

- Honest limit: notifications work while a CRM tab is open; closed-tab push would need a service worker/server.
- `GET /api/reminders` returns today, counts, overdue tasks and 14-day renewals.
- Tests: the feed (with the daily summary faked), the script, and the include on all 17 pages.
- Full local run with `PYTHONUTF8=1`: 769 passed, 7 skipped.
- Not verified: a real browser (permission prompt and a real notification).

## Step 109 — Print views for the commercial offer and the policy (2026-12-03, branch `feature/print-pdf`)

PDF export without a new dependency: two clean A4 pages open in the browser and the «Печать / Сохранить в
PDF» button calls `window.print()`; in the print dialog the owner chooses «Сохранить как PDF». The CRM does
not need a PDF library, and the browser handles Cyrillic and fonts.

- `GET /print/requests/{id}` — КП: client, request parameters, offers table (premium `5 000,00`), comment,
  generation date.
- `GET /print/policies/{id}` — policy: insurer, number, statuses, dates, premium/commission, client,
  vehicle, notes.
- Links: «Печать КП» on the request page; «Печать полиса» in the policy drawer.
- `print.css` (A4, `@media print` hides the toolbar), `print.js`.
- Tests: both pages (with faked services), 404, the button, the links; the «every page links to X» tests now
  skip the two print documents.
- Full local run with `PYTHONUTF8=1`: 774 passed, 7 skipped.
- Not verified: a real print dialog / PDF file.

## Step 110 — PostgreSQL-backed tests run in CI (2026-12-03, branch `chore/ci-postgres`)

The CI checks job now starts a disposable `postgres:17` service and sets `TEST_DATABASE_URL`, so the round-trip,
OCR and automation tests (7) stop being skipped: CI reports **781 passed, 0 skipped**. Locally they still skip
without `TEST_DATABASE_URL`; the fixtures are unchanged (they create and drop `check_<id>` schemas).

- `.github/workflows/ci.yml`: PostgreSQL service with a health check, job-level `TEST_DATABASE_URL`, step renamed.
- E2E (Playwright/Chromium) is still not in CI: the old extension e2e suite was removed with the extension, and a
  new browser suite is a separate infrastructure task; not done in this pass.
- CI green on `98c9e6b`.

## Step 111 — «Воронка»: the nearest card on top (2026-12-07, branch `fix/pipeline-order`)

The owner reported that each stage column went from the latest date to the earliest (the API returns requests
newest-created first). Each column is now sorted by the nearest start date: ISO ascending, the end date as a
tiebreaker, cards without dates last. The API order for other pages is unchanged.

- `pipeline.js`: `nearestKey`/`byNearest`, applied after filtering a column; version `20261207-1`.
- Tests: the comparator, the column sort and the asset version.
- Full local run with `PYTHONUTF8=1`: 776 passed, 7 skipped.
- Not verified: a real browser.

## Step 112 — «Данные»: a searchable, compact client picker in the danger zone (2026-12-07, branch `fix/danger-clients`)

The owner reported the danger-zone client list: the grid broke with longer names and it would grow into a huge
wall for dozens or hundreds of clients. The list is now a single scrollable column (260 px) with a checkbox, the
name (ellipsised) and the phone; a search field filters on the server (`GET /api/clients?q=`, matching name,
organization and contact value), «Выбрать всех найденных» toggles the visible page, and a live «Выбрано: N»
keeps the selection visible. Selection survives filtering; it is cleared after a deletion.

- `clients.py`/`api.py`: `list_clients(..., q=...)` and the `q` parameter on `/api/clients` (500 max, distinct join).
- `data.html`: search, select-all and counter; `danger-zone.js`: 250 ms debounce, selection set, phone line;
  `app.css`: single-column rows.
- Tests: the SQL filter, the page, the script and the CSS.
- Full local run with `PYTHONUTF8=1`: 781 passed, 7 skipped.
- Not verified: a real browser.

## Step 113 — ФЛ/ЮЛ client card, ИП/СНИЛС and DaData countries for the ВУ (2026-12-07, branch `feature/client-legal-entities`)

- Migration `0046_client_legal_fields`: `clients.legal_form`, `clients.is_sole_proprietor`, `clients.snils`;
  legacy `company`/`individual` values are normalised to `organization`/`person`.
- `ClientCreate` validation: an organization needs a name, an organisation form and a 10-digit ИНН; an
  individual entrepreneur needs a 12-digit ИНН; СНИЛС is optional and normalised to `000-000-000 00`;
  `relationship_type` now accepts `driver`.
- The client form has a ФЛ/ЮЛ switch: ЮЛ shows the legal form, name and ИНН, hides the passport and the
  client's own ВУ, keeps addresses/documents, and its drivers are linked person clients (type «Водитель»).
  ФЛ keeps the existing fields, adds «Является ИП» (reveals ИНН) and an optional СНИЛС. For ЮЛ the phone is
  optional; email stays required.
- Driver-licence country: the field is read-only «Россия» until «Иностранное ВУ» is ticked; then it becomes
  editable with DaData country suggestions. `GET /api/integrations/dadata/country` returns only unique
  Cyrillic country names; `suggest_countries` uses the `country` DaData endpoint.
- Honest limits: a new client's address is still added right after the first save (the existing address
  editor needs a client id); the country suggestions require a configured DaData key and are not verified in
  a real browser.
- Tests: model/migration, schema validation, the country endpoint, and the form wiring.
- Full local run with `PYTHONUTF8=1`: 793 passed, 7 skipped.

## Step 114 — Driver-licence editor layout (2026-12-07, branch `fix/driver-license-layout`)

The owner's screenshots showed «Сохранить ВУ» glued to the category dates, four full-width category fields, and
thin empty boxes under the country and relationship inputs.

- The A/B/C/D experience dates use `form-grid two-columns` (a 2×2 grid).
- A generic `.form-actions` rule adds `margin-top: 14px` and a gap, so the save button is not glued.
- `.relationship-candidates[hidden] { display: none; }` hides the suggestion containers: their `display: grid`
  overrode the browser's `[hidden]` rule, which produced the empty bordered boxes.
- `app.css` version `20261207-3`.
- Tests: the 2×2 grid, the action spacing and the hidden rule.
- Full local run with `PYTHONUTF8=1`: 794 passed, 7 skipped.

## Step 115 — Big client card: ВУ checkbox alignment, edit semantics, timeline height (2026-12-07, branch `fix/client-card-ux`)

- The «Иностранное ВУ» checkbox was stretched to 100% by the generic `.block-field input` rule, pushing the
  label to the right edge; the rule now excludes checkboxes and radios (also fixes the category checkboxes).
- The ВУ block is titled «Редактирование ВУ» and explains that saving replaces the current card; to keep a
  replacement history, add a new ВУ in the full client card (the big card edits the current one).
- The timeline was already capped at 25 events server-side; it now scrolls inside a 520 px panel and says
  «Показаны последние 25 событий» when the cap is hit, so the page does not grow with the feed.
- `app.css` version `20261207-4`, `client-blocks.js` version `20261207-1`.
- Tests: the checkbox rule, the edit hint/title and the timeline cap/scroll.
- Full local run with `PYTHONUTF8=1`: 797 passed, 7 skipped.

## Step 116 — Agent notes scroll in the big client card (2026-12-07, branch `fix/client-notes-scroll`)

The notes block grew with every note. It now has a fixed 340 px scrollable area (about three notes), keeps the
existing pinned-first order, and uses `overscroll-behavior: contain` so the page does not scroll while the list
is scrolled. Empty and short lists render as before.
- `app.css` version `20261207-5`.
- Tests: the note-list height/overflow rule.
- Full local run with `PYTHONUTF8=1`: 798 passed, 7 skipped.

## Step 117 — Objects and policies scroll in the big client card (2026-12-07, branch `fix/client-objects-scroll`)

The «Объекты страхования» block had the same growth problem as notes. Its list is now capped at 300 px with its
own scroll; the active-policy grid is capped at 380 px for the same reason. Both use `overscroll-behavior:
contain`.
- `app.css` version `20261207-6`.
- Tests: the two scroll caps.
- Full local run with `PYTHONUTF8=1`: 799 passed, 7 skipped.

## Step 118 — Storage sizes and safe garbage cleanup on «Данные» (2026-12-07, branch `feature/storage-cleanup`)

The data page now shows how much space the CRM uses and can clean safe garbage.

- `GET /api/maintenance/storage`: PostgreSQL database size (`pg_database_size`), scans, backup copies, import
  temp files, trash rows, idempotency keys and orphaned scan files (files without a DB row).
- `POST /api/maintenance/cleanup` (confirm): writes a safety copy, removes stale calculation attempts, old
  idempotency keys, import temp files older than 24 h and trash rows older than 30 days.
- The data page has a «Размер данных и очистка» card with formatted sizes and one «Очистить мусор» button.
  Orphaned files are shown but are not deleted automatically.
- Tests: sizes, orphans, cleanup steps and the page/script.
- Full local run with `PYTHONUTF8=1`: 804 passed, 7 skipped.
- Not verified: a real browser and a real PostgreSQL `pg_database_size` call (unit-tested with a fake session).

## Step 119 — Storage «Корзина» counts archived clients (2026-12-07, branch `fix/storage-trash-count`)

The storage card showed 0 in the trash while the card below listed a hidden client: it counted only
`deleted_items` (tasks/policies). It now returns `trash_clients` (archived clients) and `trash_items`, and the
page shows the total with the breakdown. Cleanup still does not purge archived clients — only tasks/policies
older than 30 days, and the note says so.
- `data.js` version `20261207-2`.
- Full local run with `PYTHONUTF8=1`: 804 passed, 7 skipped.

## Step 120 — Import maps and stores the «Адрес» column (2026-12-07, branch `fix/import-address`)

The owner's CSV from another CRM has an «Адрес» column; the import had no address field. Added:

- `CLIENT_FIELDS` now has «Адрес» (aliases адрес/address/…); «Описание» maps to the comment.
- `_client_values` reads the address; `run_import` creates a current `ClientAddress` for new clients and adds
  one for updated clients when it differs; addresses longer than 500 characters are a row error.
- Auto-mapping now compares **words**, not substrings: the old substring rule let the short «др» (birth date)
  match «адрес», so the address column landed on the birth date. The real sample now maps
  last_name/first_name/middle_name/birth_date/phone/email/address/comment correctly.
- Tests: the mapping of the sample headers, `_client_values` and a stored address.
- Full local run with `PYTHONUTF8=1`: 805 passed, 7 skipped.
- Not verified: the import UI in a real browser; parsing was checked against the owner's sample file.

## Step 121 — Import tasks by contact surname and deals as requests (2026-12-08, branch `feature/import-deals`)

The owner's three exports come from one CRM; the task and deal files carry the client's surname in «Контакт».

- Task dates with time (`01.07.2026 03:00`) are parsed; «Тип» values such as «Задача» map to `general`, and the
  contact surname is matched to `clients.last_name` (unique matches only; ambiguous surnames stay unlinked).
- New import kind «Сделки»: title, contact, stage, amount, close date, description, failure reason, deal ID.
  A deal becomes an `InsuranceRequest` linked to the matched client, with status from the stage (the current rows
  are «Успешно закрыто» → `issued`), close date as start/closed date, and stage/amount/description in the comment.
  Duplicate deals (title + client) are skipped; unknown contacts are skipped in preview/import.
- UI: a «Сделки» option on the import page, a «К воронке» link, and a note that deals become requests.
- Verified mapping against the owner's `activities_…csv` and `deals_…csv`; tests cover both.
- Full local run with `PYTHONUTF8=1`: 809 passed, 7 skipped.
- Not verified: the import UI in a real browser; the client base is not imported in the test environment, so a
  preview there would show skipped rows until the clients exist.

## Step 122 — Clients page: pagination and a «show all» option (2026-12-08, branch `fix/clients-pagination`)

The clients page loaded only the first 100 clients (`list_clients` default limit) with no way to see the rest.

- `list_clients(..., limit=None)` omits the SQL limit; the clients page now loads the full list.
- The toolbar has «Показывать: 20 / 50 / 100 / все», a «X–Y из Z» indicator and prev/next buttons; search and
  the table/cards toggle work with the current filtered set. Default is 50 per page.
- Tests: the unlimited query, the controls, and the Node harness (which now runs the real pagination block).
- Full local run with `PYTHONUTF8=1`: 811 passed, 7 skipped.
- Not verified: a real browser; with thousands of clients loading the full list may be heavy (paging is client-side).

## Step 123 — Analytics period, imported deals, client comment, request types (2026-12-08, branch `feature/analytics-deals-types`)

- Analytics accepts `?start=&end=`, has date inputs and «12 месяцев / Этот год / Прошлый год» presets; the chart
  renders one column per month for the chosen span (24 months for two years, etc.).
- `services/deals.py` reads imported deals (requests with source «other»), parses «Стоимость: …» from the comment,
  and adds a «Сделки из импорта» block to analytics. The big client card now has a «Сделки» block with amount/date.
- The client's comment is shown in a «Комментарий» block on the big card.
- The request form offers all insurance types (ОСАГО, КАСКО, ипотека, НС, ВЗР, имущество, ДМС, ИФЛ, другое);
  non-ОСАГО hides owner/vehicle/driver/OSAGO fields and saves a request with the policyholder only.
- Not done: a non-vehicle insurance object model — the «Объекты страхования» block still lists cars only; it needs
  a new `ClientObject` table and UI (next step).
- Full local run with `PYTHONUTF8=1`: 817 passed, 7 skipped.

## Step 124 — Non-vehicle insured objects and per-product fields (2026-12-08, branch `feature/insured-objects`)

- Migration `0047_client_objects` + `ClientObject`: type (apartment/house/room/other_building/apartments/land/other),
  title, area, address, cadastral number, market value. CRUD endpoints `/api/clients/{id}/objects`; the big card
  lists them with «+ Другой объект» and edit/delete.
- Request form product sections:
  - КАСКО: mileage, insured sum, «в кредите» and bank;
  - ипотека: object type, construct/life/title, address, area, cadastral, market value, loan rate, rate without
    insurance, bank, loan end date / term days with automatic conversion from the request start date;
  - ВЗР: Latin first/last names; НС: insured sum; имущество: type/area/address/cadastral.
- These fields are stored in `product_data_json`; reopening a request fills them back.
- Tests: schema/service/migration, card wiring, form fields and the mortgage term conversion.
- Full local run with `PYTHONUTF8=1`: 822 passed, 7 skipped.

## Step 125 — Request form: hidden blocks, unique types, owner visibility (2026-12-08, branch `fix/request-types-visibility`)

The screenshot showed the owner and usage blocks still visible for a mortgage request. The JS set `hidden`, but
author `display` rules on those elements overrode the browser's default `[hidden]` style. Added a global
`[hidden] { display: none !important; }`, so all conditional blocks hide reliably.

- The title placeholder and the section heading follow the selected type («Параметры ОСАГО» only for ОСАГО,
  «Сроки и контакты» otherwise).
- Removed duplicate types from the select: ИФЛ (merged into «Имущество») and the second ВЗР (merged into
  «ВЗР (путешествия)»); old `ifl`/`vzr` requests are shown as property/travel when opened.
- Owner is shown only for ОСАГО/КАСКО; ВЗР, НС, ипотека, ДМС and other types keep only the policyholder.
- `app.css` version `20261207-10`, `request-ui.js` version `20261207-5`.
- Full local run with `PYTHONUTF8=1`: 822 passed, 7 skipped.

## Step 126 — Case flow: one funnel, next-action task, archive, quick paste (2026-12-08, branch `feature/case-flow`)

- Universal stages: **Новая, Документы, Расчёт, КП отправлено, Андеррайтинг, Оформление, Полис оформлен**;
  отказ и отмена ушли в «Архив», а не в колонки. Добавлен статус `quote_sent`; подписи и порядок — в
  `request_statuses.py`, воронка показывает архив и модалку срока следующей задачи.
- У заявки **одна** автоматическая задача «следующее действие»: заголовок и срок зависят от этапа, при
  смене этапа та же задача обновляется, терминальный этап её закрывает; ручной срок сохраняется. Задача
  «взять в работу» и отдельная follow-up задача удалены; старт задачи больше не двигает этап.
- «Сводка дня» показывает плашку «Что сделать сейчас» с просрочкой, задачами на сегодня и продлениями.
- Быстрый ввод: кнопка «Вставить из буфера» в личных данных клиента распознаёт ФИО, паспорт, дату
  рождения, кем выдан, код подразделения и ИНН; файл можно перетащить в OCR-блок карточки.
- Ссылки WhatsApp/Telegram из карточки уже были — используются как deep links.
- Full local run with `PYTHONUTF8=1`: 828 passed, 7 skipped.
- Not verified: a real browser; existing open tasks with the old title are renamed on the next stage change
  (no startup backfill, to avoid touching the working database during startup).

## Step 127 — Pipeline height and a car from the request (2026-12-08, branch `fix/pipeline-height-vehicle`)

- Columns are capped to the viewport and their card areas scroll: 200 requests no longer stretch the page and
  leave empty columns hanging down.
- «Полис оформлен» no longer counts as active: total/active/closed now match (68 issued = 0 active / 68 closed),
  and the product `other` is shown as «Другое» on the card.
- The request window has **«Добавить автомобиль»**: search by plate, VIN, СТС or model via
  `/api/vehicles/search`; a found car is linked to the owner (`/link`), no match opens a creation form that posts
  `/api/clients/{id}/vehicles` and selects the new car automatically.
- Full local run with `PYTHONUTF8=1`: 830 passed, 7 skipped.

## Step 128 — Quick request without all the data (2026-12-08, branch `feature/quick-request`)

- The request window has **«Быстрая заявка»**: only the client and the insurance type are required; the title
  and comment are optional. It saves a draft without dates, vehicle, owner or participants and opens the case
  so the rest can be filled in later.
- The normal «Создать заявку» still validates the full form for a ready-to-work case.
- No backend change: `start_date`, `end_date` and the product data were already optional in the create schema.
- Full local run with `PYTHONUTF8=1`: 831 passed, 7 skipped.

## Step 129 — Calendar opens the task itself (2026-12-08, branch `fix/calendar-task-link`)

- Calendar task links go to `/tasks?task=<id>` instead of the request or the whole task list; `task-ui.js` reads
  the `task` parameter and opens the detail modal for that exact task.
- The calendar footnote now says «открыть карточку задачи».
- `task-ui.js` version `20261202-9`.
- Full local run with `PYTHONUTF8=1`: 832 passed, 7 skipped.

## Step 130 — One scrollbar in the funnel (2026-12-08, branch `fix/pipeline-double-scroll`)

- The viewport-height check showed a second (page) vertical scrollbar next to the column one. The column cap was
  reduced to `calc(100vh - 360px)` and the card area gets `overscroll-behavior: contain`, so the page itself no
  longer scrolls and only the column's card list scrolls.
- `app.css` version `20261207-14`.
- Full local run with `PYTHONUTF8=1`: 832 passed, 7 skipped.

## Step 131 — Final funnel scroll fix (2026-12-09, branch `fix/pipeline-final-scroll`)

- The previous cap still left the page scrollable because of the browser chrome height. The column cap is now
  `calc(100vh - 400px)`; on screens ≥1500px the seven columns share the width, so the horizontal board scrollbar
  disappears there too (below 1500px it stays, as seven 264px columns cannot fit).
- Verified in headless Chrome via CDP at 1673×761: `document.scrollHeight == innerHeight` (no page scroll),
  `board.scrollWidth == board.clientWidth` (no horizontal scroll), only the issued column's card area scrolls.
- `app.css` version `20261207-15`.
- Full local run with `PYTHONUTF8=1`: 832 passed, 7 skipped.

## Step 132 — The real funnel scroll was the board itself (2026-12-09, branch `fix/pipeline-board-scroll`)

- CDP measurement showed the page itself was not scrolling: `.pipeline-board` had `overflow-x: auto`, which also
  makes `overflow-y: auto`; its grid scroll area was **13 725 px** tall (all 68 cards), so the board scrolled
  vertically and looked like a page scroll with empty space below the columns.
- Set `overflow-y: hidden` on the board and clipped each column; only the column's card area scrolls now.
- CDP at 1900×910: `document.scrollHeight = 910 = innerHeight`, board height 543 px, no page or board vertical
  scrollbar.
- `app.css` version `20261207-16`.
- Full local run with `PYTHONUTF8=1`: 832 passed, 7 skipped.

## Step 133 — README and documentation refresh (2026-12-09, branch `docs/readme-refresh`)

- README now describes the current case flow (seven stages + archive, one next-action task), quick requests,
  non-vehicle objects, product-specific fields, client pagination, arbitrary analytics periods, the deals import,
  quick paste/drag-and-drop and the task-card link from the calendar; the duplicated n8n blocks were removed and
  the test counts are current.
- `SESSION_START` and `FORK_NOTES` are dated 2026-12-09; `AGENT_HANDOFF` counts are current.
- `ARCHITECTURE.md` request lifecycle and `DATA_MODEL.md` request statuses/client objects now match the code.
- No code changes; full local run remains 832 passed, 7 skipped.

## Step 134 — Completed cases no longer flood the funnel (2026-12-09, branch `fix/pipeline-completed-preview`)

- The «Полис оформлен» column now shows the **10 latest** completed requests and a link to «Полисы»; the archive
  shows the **12 latest** refusals/cancellations. Counters stay global.
- New `GET /api/requests/board` returns the status counts, all active requests, a 10-request issued preview and a
  12-request archive preview, so 1 000 completed cases are not loaded and rendered in full.
- Real database check: total 68, counts `{"issued": 68}`, active 0, issued preview 10, archive 0.
- `pipeline.js` version `20261207-5`, `app.css` version `20261207-17`.
- Full local run with `PYTHONUTF8=1`: 832 passed, 7 skipped.

## Step 135 — Windows installer 0.1.0 (2026-12-09, branch `feature/windows-installer`)

- Added `packaging/`: portable runtime staging, a Python silent launcher, Inno Setup script, icon, third-party
  notices and build instructions.
- Installer: per-user, no admin, Russian wizard, custom program and data folders, 2 GB free-space check,
  desktop/Start-menu shortcuts, silent `pythonw.exe launcher.py` start, PostgreSQL on port 5433, preservers data
  on uninstall.
- Built `AutoInsurer-0.1.0-Setup.exe` (194 MB compressed; portable folder 774 MB) and tested silent install,
  first-run DB init, launch/HTTP, graceful `/api/system/shutdown`, and silent uninstall preserving the data dir.
- n8n is not bundled (separate optional install); update check is the next step.
- Full local run with `PYTHONUTF8=1`: 834 passed, 7 skipped.

## Step 136 — Installer data-folder race, release 0.1.1 (2026-12-09, branch `fix/installer-data-link`)

- The post-install launcher could race with the `--install` launcher: `link_data` checked `Path.exists` before
  `mklink`; the other process created the junction first and the second failed with «уже существует», showing a
  message with cmd's OEM mojibake. It now uses `os.path.lexists`, rechecks after a failed `mklink`, and does not
  show raw cmd output; the postinstall launch is an unchecked option.
- Bumped to **0.1.1**; rebuilt and tested silent install, launch, graceful shutdown and uninstall preserving data.
- Full local run with `PYTHONUTF8=1`: 834 passed, 7 skipped.

## Step 137 — Update check and in-app help (2026-12-09, branch `feature/update-help`)

- `GET /api/system/update` checks GitHub Releases at most once every 14 days and caches the result in
  `data/update-check.json`; a dismissible banner appears when a newer version exists. Failures retry after a day
  and never block the CRM.
- Added the **«Справка»** page (`/help`) and a «Справка» entry in the sidebar of every page. The page works
  offline and links to the GitHub Wiki and to the Markdown source in `docs/wiki`.
- Prepared Wiki pages (`docs/wiki/`) and `packaging/publish-wiki.ps1`. GitHub only creates the wiki Git repository
  after the first page is saved in the web UI, so the pages are published after that one-time click.
- Bumped version to **0.1.2**; rebuilt the installer and checked `/help` and `/api/system/update` on a real
  installation.
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 138 — Wiki published (2026-12-09, branch `docs/wiki-publish`)

- The owner created the first GitHub Wiki page; `packaging/publish-wiki.ps1` then published all pages from
  `docs/wiki`: Home, Installation, Clients, Requests, Tasks, Policies, Data, Analytics, OCR, FAQ and `_Sidebar`.
- The in-app «Справка» page now links to a live Wiki; the README documentation list includes it.
- No code changes.

## Step 139 — Light-theme footer, version check, analytics and n8n docs (2026-12-09, branch `feature/ui-version-n8n`)

- Sidebar footer and «Выход» use the sidebar text colour in Standard; they are readable on the dark sidebar.
- The brand shows `v0.1.3`; clicking it forces `/api/system/update?force=true` and shows the update banner or a
  short «последняя версия»/«нет связи» notice.
- The analytics columns got a bottom gap before «Сделки из импорта»; the deals block is hidden when no deals have
  ever been imported.
- The demo insurer is hidden from «Интеграции» (kept as an internal test connector).
- Added the n8n card in «Интеграции», the n8n Wiki page and the installer's «n8n — инструкция» shortcut/link.
- Bumped to **0.1.3**; tested install, version link, n8n card, hidden deals block and uninstall.
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 140 — Installer opens the n8n Wiki link (2026-12-09, branch `fix/installer-url`)

- The finish-page «Открыть инструкцию по n8n» started only `CreateProcess` on the URL and Windows reported
  «Не удается найти указанный файл». Added the Inno `shellexec` flag so the URL opens in the default browser,
  like the Start-menu «n8n — инструкция» shortcut.
- Bumped to **0.1.4** and rebuilt the installer; the app itself is unchanged.
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 141 — Data folder page and documentation audit (2026-12-09, branch `fix/installer-data-page-docs`)

- The data-folder page had an empty field prompt, so it could look like a blank page; it now has a visible
  «Папка данных:» label, and the Ready page shows the chosen data folder before installation.
- Added `docs/README.md` with a map of current and historical documents. Marked old development context,
  redesign/fork plans and dated logs as historical; refreshed `TECH_STACK.md`, `WISHLIST.md`, `AGENT.md`,
  `ARCHITECTURE.md` (portable PostgreSQL, data folder, n8n not bundled) and version/count references.
- Bumped to **0.1.5**; verified the data page in the interactive installer (field, default path and prompt).
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 142 — Help link on data pages, theme button label (2026-12-09, branch `fix/help-data-theme`)

- Pages with the active «Данные» item (`data.html`, `import.html`, `reasons.html`, `templates.html`) had a
  different active-link markup and therefore no «Справка» item. Added it and extended the template test.
- Renamed the sidebar button «Оформление» to the shorter «Тема»; the panel title remains «Оформление интерфейса».
- Bumped to **0.1.6**, rebuilt the installer and verified `/settings/data` serves both «Справка» and «Тема».
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 143 — Duplicate «Справка» on the help page (2026-12-09, branch `fix/help-duplicate`)

- The script that added the missing help link on data pages also inserted a normal link before the already
  active «Справка» on `help.html`. Removed the duplicate and strengthened the test to require exactly one
  `/help` link per page.
- Bumped to **0.1.7**, rebuilt the installer.
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 144 — Program folder page on upgrade (2026-12-09, branch `fix/installer-dir-page`)

- On an existing installation Inno Setup's default `DisableDirPage=auto` hid the program-folder page, so only
  the custom data-folder page was shown. Set `DisableDirPage=no`; the wizard now always asks for the program
  folder (pre-filled with the previous path) and then the data folder.
- Bumped to **0.1.8**, rebuilt the installer and checked the directory page in the interactive wizard.
- Full local run with `PYTHONUTF8=1`: 838 passed, 7 skipped.

## Step 145 — Closing the tab stops the CRM (2026-12-09, branch `feature/browser-close-shutdown`)

- The «Выход» button stops the server only when clicked; closing the tab/browser left the app and PostgreSQL
  running. Added `/api/system/leaving` and `/api/system/heartbeat`; `shutdown.js` sends a heartbeat every
  3 seconds and a `pagehide` leaving signal. `main.py` watches: leaving + no heartbeat for 10 seconds stops
  the server; 60 seconds without any heartbeat is a fallback. Internal navigation/reload sends leaving and a
  fresh heartbeat, so it does not stop the app.
- Removed the blocking `window.confirm` from «Выход» and the `beforeunload` browser prompt: no extra dialogs.
- Bumped to **0.1.9**, rebuilt the installer; endpoint and watchdog unit tests added.
- Full local run with `PYTHONUTF8=1`: 840 passed, 7 skipped.
