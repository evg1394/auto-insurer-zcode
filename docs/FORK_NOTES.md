# Fork notes — this is now an independent project

Status: 2026-12-09. Read this together with `docs/AGENT_HANDOFF.md` (the product rules still apply).

## What this folder is

- This is the **fork**, an independent continuation of AutoInsurer CRM. It started from
  `evg1394/auto-insurer` branch `crm-foundation` at commit `22e026b` (2026-11-14) and develops on its own.
- Repository: https://github.com/evg1394/auto-insurer-zcode, working branch `fork-main`.
- Local folder on the owner's PC: `D:\AutoInsurer\auto-insurer-zcode` — a full copy with its own `.venv` and
  `.env`. The previous fork (`evg1394/auto-insurer-fork`, `D:\AutoInsurer\fork-auto-insurer`) and the original
  line (`evg1394/auto-insurer`, `D:\AutoInsurer\auto-insurer`) belong to other agents: do not edit, merge or
  push there. This repository has no `upstream` remote on purpose.

## Branches

- `fork-main` — the trunk of this project.
- `feature/<task>` for each piece of work, merged into `fork-main` after checks. Branch history is kept.

## Checks

GitHub Actions (`.github/workflows/ci.yml`) runs pytest, Ruff and `node --check` on every push to
`fork-main` and on every pull request. The same commands are handy locally before a merge:

```powershell
cd D:\AutoInsurer\auto-insurer-zcode
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js) { node --check $f.FullName }
git diff --check
```

`tests/test_request_status_history.py::test_migration_chain_renders_offline_sql` used to fail on Windows;
it was fixed in `c20577e` and passes now. CI on Linux remains the reference. Run local checks with
`$env:PYTHONUTF8='1'` so Python reads the UTF-8 console output correctly.

Pushing a change to `.github/workflows/ci.yml` itself needs the GitHub CLI token to have the `workflow`
scope (`gh auth refresh -s workflow`); ordinary code pushes do not.

## Running it for a look

`start-crm.cmd` in this folder applies migrations and opens the CRM on port 8898 and the browser.
The manual command is the same app without the migration step:

```powershell
cd D:\AutoInsurer\fork-auto-insurer
.\.venv\Scripts\python -m uvicorn auto_insurer.api:app --port 8898
```

Then open http://127.0.0.1:8898. It uses the same local SQLite database as the main copy (same `.env`), so data
is shared, but the second instance does not disturb the first one on port 8765.

## Current state — 2026-12-19 (version 0.3.6)

- Branch `fork-main`, database revision `0005_renewal_fallback_due` (SQLite only; PostgreSQL removed in 0.2.0).
  `start-crm.cmd` runs
  `alembic upgrade head` on every start, so a checkout on this PC never meets an outdated schema.
- 0.3.6: a renewal task for a policy added inside the 60-day window no longer starts due today; it is due 14
  days before the policy end (or on the end date when less than 14 days remain). Migration 0005 fixes such
  existing tasks without manual edits.
- 0.3.5: in-app Help and the Integrations page now describe remote n8n, the compact feedback control and
  the new restore behaviour; README and Wiki are synchronised; FastAPI version = 0.3.5.
- 0.3.4: archive restore validates paths, stages scans and rolls them back, and reports missing
  scans explicitly; upload bodies are limited while streaming and scans are served from disk; idempotency
  serializes same-key requests and caps buffered responses; quote undo uses the `auto_rejected` flag
  (migration 0004); maintenance/backup/integration APIs need the page token, the web UI and foreign hosts stay
  local, while remote n8n is allowed only with its automation API token; escaped Cyrillic strings were decoded;
  the feedback control is a compact «!» that expands the form link; FastAPI version = 0.3.4.
- 0.3.3: a floating «Обратная связь» link to the Yandex form on every page (plus Help and About); the
  server no longer stops itself after sleep or a throttled background tab because of a stale heartbeat.
- 0.3.2: search after the SQLite move is fixed: Unicode case folding, search by phone/plate/VIN, by task
  participants/vehicle/policy number and by policy vehicle; request policies get their vehicle (migration
  0003); clicking a Gantt bar opens its menu again, including policy-issue bars.
- 0.3.1: the calendar and the Gantt chart include policy-issue tasks; Gantt bars are
  live: active bars grow to today, overdue bars keep growing, completed bars end on the actual completion
  date, and a "today" line marks the current day.
- 0.3.0: the interface now has one **Tasks** section: policy-issue tasks (the former
  requests) are shown together with simple tasks (types: policy issue, renewal, call, greeting, other);
  the stage board is a view inside Tasks; the old Requests/Funnel labels are gone. Storage keeps the existing
  `requests` and `tasks` tables, so no data is lost. 0.2.2 stopped request stages from creating tasks, made
  the licence issue date optional and let a driver be added as a new client.
  0.2.1 fixed private data writes on Windows through `AUTO_INSURER_DATA_DIR`; license MIT (`LICENSE`),
  third-party licenses in `THIRD-PARTY-LICENSES.txt`,
  the About page (`/about`) with license and donation info (`FUNDING.md`, QR code).
- Done since the fork became independent (steps 32–65 in `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`):
  full-data backup and restore («Данные»), «Выход» with a graceful shutdown, the client card's policies and
  history blocks, search across clients/requests/policies with Ctrl+K, client cards with policy/request
  numbers, the `/analytics` page, commission (КВ) on policies and in analytics, scans of client documents,
  the real «Полисы» and «Документы» pages with filters, client/request links and scan downloads, two new
  themes («Тихий люкс», «Обсидиан и шампань»), a real «Задачи» page, automatic request tasks with one-click
  «Взять в работу / Отменить», the agent's request stages (Черновик … Ожидает оплаты … Полис выпущен)
  with the final labels «Отклонена агентом» / «Отменена клиентом», and the Customer 360° client page.
  Stage 4 (steps 58–61) added agent notes, message templates with WhatsApp/Telegram sending and a send log,
  per-block editing drawers on the client card with the endorsement warning, and timeline filters.
  Steps 62–65 added saved import column profiles, the automation API token and activity journal for the
  local n8n, the «Сводка дня» page and `GET /api/automation/daily` with an importable workflow example, and
  policy-linked tasks (including the renewal task) with a friendly duplicate-policy error. Step 66 added the
  client base export (CSV/XLSX, import-compatible columns) and the «Опасная зона» on `/settings/data` with
  bulk deletion and a full reset, each preceded by an automatic safety copy. Step 67 lets the agent add a
  policy a client brought from another agent: it is marked «внешний», tracked in coverage and renewals with a
  reminder task, and excluded from sales analytics. Steps 69–72 added policy editing/deleting, configurable
  refusal reasons with analytics, idempotency keys for n8n writes, and a month calendar of open tasks.
  Step 73 added two premium themes (Deep Emerald, Carbon & Electric Blue) and fixed the low-contrast «Выход»
  button in «Тихом люксе». Step 74 gave task rows a horizontal gutter in every theme. Step 75 (2026-11-30)
  made the task import keep overdue tasks as overdue instead of rejecting them, and fixed a calendar-dependent
  test that had turned CI red on 2026-11-30.
  Step 76 replaced the JSON-only backup with a ZIP archive that includes every document scan; a
  scan-less archive is an explicit choice (a warning, a «noscans» file name suffix and a manifest flag),
  and restore handles both. The backup round trip is covered by tests against a disposable SQLite
  database (`tests/test_backup_archive.py`).
  Step 77 fixed the light task-row hover in Gloss. Step 78 added two read-only n8n feeds —
  `GET /api/automation/renewals` and `GET /api/automation/tasks/overdue` — with importable workflows.
  Step 79 delivered offline OCR (stage 5): RapidOCR + ONNX Runtime with a Cyrillic PP-OCRv5 model in
  `models/ocr`, parsers for the Russian passport (MRZ with check digits), driving licence, СТС and ПТС,
  and the «Распознать документ» card on `/documents`. OCR is an optional extra (`.[ocr]`; DirectML via
  `.[ocr-gpu]` on Windows) and the CRM keeps working without it. Step 80 fixed recognition on a real
  photographed passport: MRZ lines with mixed Cyrillic/Latin are normalised, reliability is judged per
  field, names and the issuing department come from the page when the MRZ is doubtful, and a doubtful
  series/number is shown with a low confidence instead of an empty field. Step 81 added a second pass
  on the page rotated 90° left when no document number is found (passport series/numbers are printed
  vertically); the two passes are parsed separately and merged field by field by confidence. Step 82
  moved the model warm-up into the background, opens the browser only when the port accepts
  connections, silences the harmless RapidOCR warning about the blank warm-up image, and runs the
  rotated pass on a 1000-pixel copy (about twice as fast). Step 83 moved recognition into the client
  card: the «Документы» block recognises a photo and writes the result — passport fields into the
  client, a driving licence as a ВУ record, СТС/ПТС as a client document with its scan; the documents
  page keeps its last result in sessionStorage while the agent walks to a card and back. Step 86
  (2026-12-02) made the snapshot version race retry instead of failing when two saves of one request
  compute the same next version. Step 87 fixed OCR on the owner's real photos: СТС is no longer detected
  as a ПТС, the VIN keeps its legal «Z», the СТС number accepts «№» and its owner comes from the back
  page, the ВУ expiry is no longer the issue date, and the ВУ birth date and categories are read. Step 88
  reads the ВУ back page: category experience from columns 10/11/12, and when column 10 is empty the start
  is 31 December of the year in field 14; the client card merges the two sides of a licence and writes the
  category dates. Step 89 added the task kanban at `/tasks?view=kanban`: columns «Новые / В работе /
  Выполнено», drag a card to the next status, the buttons and filters stay. Step 91 added the Gantt view
  at `/tasks?view=gantt`: a day/week/month timeline with bars from start to due, status tones and
  «Раньше / Сегодня / Позже»; a click opens the task. Step 92 made it interactive: a status menu on a
  click, drag/move and edge resizing with `PATCH /api/tasks/{id}/schedule`, dates on the bars, the
  Все/Закрытые/В работе/Открытые filter, and in-progress overdue bars that grow up to today. Step 95 made
  the drag day-precise on every scale: bars are placed by day over a flex track, not by table columns.
  Step 97 added finish-to-start task dependencies (migration `0044_task_dependencies`): the «Связать» mode
  links a predecessor to a dependent task, arrows join the bars, and moving a task pushes its active
  successors forward. Step 105 added a client trash: «Удалить карточку» only hides a client, and now the
  «Данные» page has a «Корзина» card that brings it back. Step 106 extended it to tasks and policies
  (migration `0045_deleted_items`): deletion keeps a JSON payload, restore recreates the row, and «Удалить
  навсегда» purges the trash record. Step 107 added a «Создать задачу» action on the client 360 card: the
  request modal opens with the client, contacts, driver licence and vehicle; a single vehicle is preselected.
  Step 108 added browser reminders: a sidebar button enables notifications for overdue tasks and 14-day
  renewals; the page polls `/api/reminders` every five minutes while the tab is open. Step 109 added A4 print
  views for the commercial offer and the policy; PDF is produced by the browser's print dialog (no new
  dependency). Step 111 sorts each «Воронка» column by the nearest start date, so the closest card is on top
  (the API order for other pages is unchanged). Step 112 made the danger-zone client list a searchable
  single-column picker with a selected counter; `/api/clients` accepts `q`. Step 113 added ФЛ/ЮЛ client
  fields (legal form, ИП, ИНН, СНИЛС), driver links for organisations and DaData country suggestions for a
  foreign driver licence. Step 114 fixed the ВУ editor layout: two-column categories, space above the save
  button, and hidden suggestion boxes no longer draw empty borders. Step 115 fixed the big-card ВУ checkbox
  alignment, labelled the editor as a replacement of the current card, and made the 25-event timeline scroll
  in a 520 px panel. Step 116 capped the agent-notes list at about three visible notes with its own scroll.
  Step 117 capped the objects and active-policy lists in the same way. Step 118 added a «Размер данных и
  очистка» card on «Данные»: database/folder sizes plus a «Очистить мусор» action that writes a safety copy
  and removes stale attempts, old idempotency keys, import temp files and trash rows older than 30 days.
  Step 119 made that card count archived clients in the trash as well as deleted tasks/policies. Step 120 added
  the «Адрес» column to client import (stored as a current address) and switched auto-mapping from substring to
  word matching, so «др» no longer captures «адрес». Step 121 added task linking by the contact surname, time-aware
  date parsing for task exports, and a «Сделки» import kind that creates client-linked requests with the stage
  mapped to a request status. Step 122 made the clients page load all clients and page them client-side with
  20/50/100/all options. Step 123 added an arbitrary analytics period, imported-deal figures on analytics and the
  client card, the client comment block, and all insurance types in the request form. Non-vehicle insurance
  objects are still pending (the objects block lists cars only). Step 124 added non-vehicle insured objects
  (flat/house/room/land) and per-product request fields for KASKO, mortgage, VZR, accident and property.
  Step 125 fixed conditional block visibility (global `[hidden]`), merged duplicate types and hid the owner
  for non-vehicle products. Step 126 reworked the case flow: one universal funnel, an archive for refusals,
  one next-action task per request, a startup hint and quick clipboard/file input. Step 127 made the pipeline
  columns scroll and added vehicle search/create directly in the request window. Step 128 added «Быстрая задача»
  that needs only the client and the insurance type. Step 129 made calendar task links open the exact task card.
  Step 130 removed the extra page scrollbar in the funnel. Step 131 made the seven columns fit wide screens and
  removed the leftover page scroll. Step 132 found and removed the board's own vertical scroll area. Step 134
  capped the completed/archive previews and added the `/api/requests/board` endpoint. Step 135 added the Windows
  installer and the `packaging/` build scripts; version 0.1.9 is tagged and published, and the repository is public.
  Step 137 added the 14-day update check, the in-app `/help` page and the Wiki/Markdown help sources.
  Step 138 published the Wiki pages. Step 139 fixed the light-theme sidebar footer, added the version/force-check
  link, analytics spacing, conditional deals and the n8n documentation/card. Step 141 fixed the installer data
  page and refreshed the documentation set. Step 142 restored the help link on data pages and shortened the
  theme button. Step 144 forces the program-folder page on upgrades. Step 145 stops the CRM shortly after
  the last tab closes, without browser confirmation dialogs.
  The agreed redesign plan is in `docs/REDESIGN_PLAN.md`.
- Checks: **900 tests pass**, Ruff and `node --check` clean, GitHub Actions green. E2E
  (Playwright/Chromium) is not in CI yet — a separate infrastructure task.

Known limitations / debt:

- SQLite is the only database. Alembic starts from `0001_initial` and creates the schema from the models;
  future schema changes for an existing SQLite file need SQLite-compatible migrations (`render_as_batch`
  is enabled). Data from old PostgreSQL versions can be moved through the JSON backup: export, then
  restore into a fresh SQLite file.
- The funnel cards and request form still duplicate some status/insurance-type labels in JavaScript
  (`pipeline.js`, `request-ui.js`, `client-workspace.js`) instead of taking them from the API.
- `api.py` and `request-ui.js` are still large monoliths; the form now saves through one `/full` endpoint,
  but the code behind it has not been split into modules yet.
- The Windows installer is unsigned and E2E (Playwright) is not in CI.

## Next tasks, in the owner's order

The owner confirmed n8n runs locally; the foundation is ready (token, event journal, daily summary).

1. OCR next steps: PDF scans and multi-page documents, filling the client card from recognised fields.
2. n8n: the owner imports the three ready workflows (daily summary, renewal control, overdue
   escalation) and sets the Telegram chat ID.
3. Connect the n8n daily summary to Telegram using `docs/N8N_LLM_SCENARIOS.md` and
   `docs/n8n/daily-summary.workflow.json` (owner's action in n8n; idempotency keys are ready, step 71).
4. **Stage 5** — OCR/PDF import, only after the owner decides about external services.
5. Wishlist: the task kanban (step 89) and the Gantt (step 91) are done; authentication and a visual
   review in Gloss / a narrow PC window remain.

Other ideas remain in `docs/WISHLIST.md`.
