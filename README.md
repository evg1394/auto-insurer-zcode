# Auto Insurer CRM

Local-first desktop CRM for an insurance agent.

## Current foundation

- Python 3.14+
- PostgreSQL
- SQLAlchemy 2.x
- Alembic migrations
- FastAPI local API
- Local web UI opened as a desktop-style application
- n8n integration boundary reserved for the local API

## Current vertical slices

### Clients

- `clients`, `client_contacts` and `client_relationships` PostgreSQL tables;
- client create/list/read/update service functions;
- insurance contacts with strict mobile phone and personal email validation;
- live phone duplicate lookup while entering a number;
- family/related-client links while keeping each person as an independent client;
- client card editing in the local web UI;
- per-client `⋮` action menu rather than inline action buttons;
- visible count of open tasks attached to a client;
- client card includes the client's open tasks and allows opening their details;
- the `Задачи (N)` action opens a dedicated task list for that client rather than unexpectedly opening the client editor;
- legal entities show their organization name in the list (before, the name cell was empty);
- clicking the client's name opens the Customer 360° page; only working actions are shown (dead «Полисы/История/Документы» placeholders removed);
- the phone and e-mail columns fall back to any client contact, so a client is never shown without contacts;
- «/» jumps to the client search field, Escape clears it;
- on a phone width the list opens in the card layout automatically (the table needs sideways scrolling);
- the client card works as the client's workspace: «Полисы клиента» (number, insurer, dates, vehicle, price,
  payment, days left, «Открыть заявку») and «История» (recent status moves across the client's requests), both
  loaded from `GET /api/clients/{id}/policies` and `GET /api/clients/{id}/history`;
- the «Карточки» layout is a real card grid (two per row on a desktop, one on a phone): each card shows the
  numbers that matter — «1 полис · до 30.11.2027» (red when it expires within 30 days) and «N заявок в работе»
  — from `GET /api/clients/stats`; the table layout hides them.

### Customer 360°

`/clients/{client_id}` is the client's whole picture on one page (stage 2 of the redesign). Opening a client
from the list (name, «Открыть» or double-click) goes here; old plain `/clients?open=…` links redirect to it.
The page has a sticky header (name, type, birth date, click-to-copy contacts, phone/WhatsApp, active policies,
premium, commission, open tasks) and three columns:

- **left**: personal data, addresses, current driver licence, vehicles, documents with scan links;
- **centre**: active policy tiles with a term progress bar and days left (green → yellow at 45 days → red at
  14), a collapsible policy archive, «Следующее действие» (the earliest open task), recent requests and a
  unified event timeline (requests, status changes, policies, tasks, documents, quotes);
- **right**: a coverage checklist (ОСАГО/КАСКО/Ипотека/Имущество/ДМС/Несчастный случай based on active
  policies), active quotes, and quick actions.

Editing still opens the full client dialog (`/clients?open=…&edit=1`), where every field and section remains
available; requests open in their dialog from the page. Values with dotted underlines are copied on click.
Tests: `tests/test_client_360.py`.

### Vehicles

- reusable vehicles are linked to client cards;
- VIN, body number and chassis number are optional alternative identifiers;
- registration number and STS are optional for unregistered/new vehicles;
- PTS/ЭПТС/STS fields have strict validation, with a special mode for ПСМ and foreign vehicles;
- ГРЗ allows only the permitted Russian/Latin look-alike letters plus digits;
- make/model autocomplete uses the Cars Base public mark/model catalog when available, while manual entry remains possible.

### Dashboard and tasks

The CRM home page is now an operational dashboard rather than the client list. It shows:

- overdue tasks;
- tasks due today;
- tasks due within seven days;
- open task count;
- quick access to clients and task creation.

Dashboard task cards are operational buckets: «Требует внимания», «На сегодня — задачи» and «Следующие 7 дней». The counters follow the same date boundaries, and individual tasks open a detail dialog.

The «Задачи» sidebar entry is a separate page now (`/tasks`), not an anchor on the dashboard. The dashboard
stays the day's picture; `/tasks` is the whole task notebook:

- filters by status (open/completed/all), due-date window (any/overdue/today/next 7 days) and task type,
  plus free-text search across the task title, client name and request title;
- five clickable counters (overdue, today, next 7 days, open, completed) that jump to the matching filter;
- every row shows the type, client link, request link, dates, days left and annual recurrence; clicking a
  row opens the task detail dialog with «Редактировать»/«Удалить»/«Завершить», the «Завершить» button is also
  on the row;
- «+ Новая задача» opens the creation dialog on the home page (`/?newTask=1`), so creation lives in one place.

Tests: `tests/test_tasks_page.py`.

Task details can be completed directly from the detail dialog. Completion gives visible feedback and reloads the dashboard so the task disappears from the open-task view; annual tasks continue through the smart recurrence confirmation flow when manual date edits require a choice.

Tasks support:

- client association;
- start and due dates;
- task type;
- annual recurrence;
- completion;
- smart annual recreation of the next task;
- filtering by client through the API;
- visible completion feedback rather than silent state changes.

Every insurance request now creates exactly one automatic task «Заявка: <название>» (type «По заявке»,
due the next day). Such a task can be **taken into work** or **cancelled in one click** — on the tasks page,
in the task dialog and in the request dialog. «Взять в работу» keeps the task in the active list and moves a
new request forward (it starts the request work); «Завершить» closes the task when the work is done;
«Отменить» stops the reminder without deleting the record. A request moving to `issued`, `refused` or
`cancelled` closes its active automatic task, so no orphan reminders are left. Manual task creation inside a
request is gone; manual tasks stay for work that is not tied to a request.
Tests: `tests/test_request_auto_task.py`.

For annual tasks, the recurrence engine uses calendar-year arithmetic rather than `+365 days`. The original schedule is preserved. If the user changes task dates manually, closing the task asks whether the next occurrence should follow the original schedule or the manually edited schedule.

The long-term renewal design is to bind renewal tasks to the actual policy end date. That policy-aware layer will be implemented when policies are introduced; the generic annual recurrence foundation is already in place.


### Requests and insurance cases

- insurance request/case entity separate from clients and operational tasks;
- multiple request participants with insurance roles;
- reusable insured objects and vehicles;
- OSAGO request parameters and validation;
- request-specific driver snapshot and derived application driving-experience date;
- Request ↔ Task relation with renewal-task defaults.
- Request stages: **Черновик → На расчёте → Ожидает документы → Андеррайтинг → Ожидает оплаты →
  Полис выпущен**, plus final **Отклонена агентом** and **Отменена клиентом**. A new request starts as «Черновик»; taking its
  automatic task into work moves it to «На расчёте». «Полис выпущен» is set only by recording a policy,
  «Ожидает оплаты» only after an offer is marked as sent to the client, and from «Полис выпущен» only
  cancellation is possible. Existing statuses and status history are migrated by `0035_request_stages`.
- **Driver licences are reused, not retyped.** When a driver is added to a request, the client's current ВУ is
  filled in automatically (series, number, issue date and category experience) and a saved previous ВУ is
  offered from history. A dropdown «ВУ из карточки клиента» lets the agent pick another saved licence (current
  or previous) or fill the fields manually, and «Прежнее ВУ из карточки» does the same for the previous one.
  If the agent changes the licence data in the request, saving the request makes it the client's new current
  ВУ (the old one stays in history); identical data does not create a duplicate. Changing the driver to another
  client clears the previous client's licence and loads the new one's saved data.
- **Requests open on their own page.** `/requests/{request_id}` shows only the request card (sidebar and theme
  available, no client tab and no client card behind it). Closing the card returns to the page the agent came
  from (`history.back`), or to `/clients` when the page was opened directly. Dashboard, task, policy, search,
  pipeline and client-360 links all use this page; old `/clients?open=…&request=…` links also open only the
  request now.

### Client identity and document history

- current passport data is stored directly on the client record; existing client cards show a compact passport summary with an explicit «Изменить» action, while new clients can enter passport details directly;
- passport replacements overwrite the current values; passport history and passport rows in the reusable document registry are intentionally not stored;
- reusable client document metadata with current/historical records remains available for STS, PTS/ePTS, insurance policy, mortgage/credit documents, EGRN extract and other supporting documents;
- vehicle registration documents are linked to a vehicle already associated with the client;
- document metadata is stored in the database and the scanned file separately on disk (see «Documents and scans»);
- reusable vehicle records with client links;
- historical driver licenses with one current VU per client;
- category-specific A/B/C/D experience start dates;
- replacement creates a new current VU and preserves the previous record as historical.

### Request document selection and snapshots

- request form can select reusable documents belonging to the request participants and the selected vehicle;
- selection is stored separately for each request and can be empty, so missing documents do not block manual work;
- request snapshot versions include the selected document metadata, and later edits to client document records do not rewrite previous snapshots;
- API endpoints: `GET /api/requests/{id}/documents` and `PUT /api/requests/{id}/documents`.

Scans are attached from the client card (see «Documents and scans»).

### Calculation attempts and quotes

- provider-neutral calculation attempts tied to a saved request-data snapshot;
- multiple insurer quotes per attempt, with premium, validity and provider metadata;
- manual recording of offers and selecting/rejecting an offer with a refusal reason;
- no live insurer or aggregator integration yet; the connector layer remains a later step.

API endpoints:

```text
GET   /api/requests/{request_id}/calculations
POST  /api/requests/{request_id}/calculations
GET   /api/requests/{request_id}/quotes
POST  /api/requests/{request_id}/calculations/{attempt_id}/quotes
PATCH /api/requests/{request_id}/quotes/{quote_id}
```

### Issued policies

- a policy is recorded separately from the selected offer; picking an offer fills insurer, product and premium;
- the policy form also records the agent's commission (КВ) — optional now, shown in the policy list and the client card;
- the policy number may stay empty while the policy is unpaid and can be added later with «Изменить»
  (`PUT /api/requests/{request_id}/policies/{policy_id}`); it is required once payment is partial/paid;
- recording a policy (status issued/active) moves the request to «issued» and creates a renewal task 60 days before the policy ends.

### Directories «Полисы» and «Документы»

The sidebar entries are real pages now (previously `#policies` and `#documents` placeholders).

- `/policies` — every issued policy in one list with totals above it (policies in the list, active now,
  ending in the next 30 days, premium and commission sums). Filters: free text (client, policy number,
  insurer, product, car), insurer, policy status, payment status, end-date window (active / ending in
  30 days / expired) and «заканчиваются до» date. Each row links to the client card and to the exact
  request; the vehicle and commission are shown in the row. Filters live in the query string, so the page
  works without JavaScript and a filtered view can be bookmarked. `/documents` — every client document with
  filters by client name, car (make, model, plate, VIN), document type and «только текущие», plus the
  download link for the scan where one was attached. Both pages are rendered on the server from
  `services/policy_directory.py` and `services/document_directory.py`; organization clients are shown by
  their company name.
- Tests: `tests/test_policy_documents_pages.py`.

### Policy drawer and renewals 60/30/14

- **Policy drawer:** clicking a policy number on `/policies`, a policy tile (or archive row) on the Customer 360°
  page, or «Карточка» on the renewals page opens a slide-over without leaving the page. It shows status,
  insurer, product, number, premium and commission, a term progress bar with days left, payment status,
  vehicle, request and client. Actions: «Продлить в 1 клик», «Открыть заявку», «Клиент» and «Задача по
  полису» (creates a linked task due tomorrow). Closing by ×, backdrop or Escape keeps the current page.
- **Renewals page `/renewals`:** policies ending in the next 60 days, grouped into the red zone (14 days),
  30 and 60, with counts, total premium and «осталось N дн.». Policies that already have a later policy for
  the same car/product are hidden (same rule as the dashboard). Each row opens the drawer or renews in one
  click; the renewal creates a draft request titled «Продление: <insurer> — <client>» with the policy's
  client, vehicle, participants and product data, plus the automatic renewal task. Repeated clicks return
  the existing open renewal request instead of duplicating it.
- The automatic renewal task is now created **60 days** before the end date (previously 30), matching the
  tracker. Backend: `services/renewals.py`, `GET /api/policies/{id}`, `POST /api/policies/{id}/renew`;
  UI: `policy-drawer.js`, `renewals.html`. Tests: `tests/test_renewals.py`.

### Integrations centre

Page `/settings/integrations`: per provider an on/off switch, a write-only key field, a «Проверить» button
and the last check result. Keys are stored encrypted in the database (Fernet; the key comes from
`AUTO_INSURER_SECRET_KEY` or the auto-created, git-ignored `data/secret.key`) and are never returned by
the API or written to logs. A key in `.env` still works when nothing is stored in the database.
Design: `docs/INTEGRATIONS_DESIGN.md`.

```text
GET    /api/integrations
PUT    /api/integrations/{provider}
DELETE /api/integrations/{provider}/secret
POST   /api/integrations/{provider}/check
GET    /api/connectors
POST   /api/requests/{request_id}/calculations/run
```

### Browser assistant (extension)

The `extension/` folder is a Chrome/Yandex/Edge extension in the spirit of «СекретарЪ»: it takes the saved
request data from the CRM, fills forms in the agent's own logged-in insurer cabinets (through per-site
*adapters*) and returns the prices to the request. Pairing uses a code created on the Интеграции page;
`/api/extension/*` routes require it. Adapters exist for a local practice page, for **НЭП (el-polis.ru) OSAGO form** (main target; fill-only, written from a structure dump with stable field ids, not yet verified on the live site) and for the Pampadu OSAGO form (parked, not ticked by default) (**fill-only**: it never presses
«Рассчитать»; written from a field list, not yet verified on the live site; results are not collected yet).
Other sites need adapters written against their pages (the popup can describe a page's fields without any values).
Install and use: `extension/README.md`; design and limits: `docs/BROWSER_ASSISTANT_DESIGN.md`.

### Working in a fork

`docs/FORK_BRIEF.md` is the task brief for another agent that works in its own fork (rules, workflow, priorities, report format).

### Themes

Four themes under «Оформление», all static (no animation):

- **«Standard»** — the original light interface.
- **«Gloss / Glass»** — dark glass with selectable accent colours and static background presets; page fields
  and dialog forms are re-skinned, text inside dialogs is checked for WCAG AA contrast (history:
  `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`, steps 26–28).
- **«Тихий люкс»** — light and warm: alabaster `#f6f5f0`, white cards, ink text `#1c1917`, bronze accent
  `#9a7b2c` (buttons use a deeper bronze so white text stays readable; links use `#7a5f1f`).
- **«Обсидиан и шампань»** — dark premium: obsidian `#0b0d10`, surfaces `#13161c`, champagne gold
  `#d4af37`. Cards, tables, dialogs, the keyboard search, the pipeline board and the new directory pages are
  re-skinned; the gold accent and near-black button text keep WCAG AA contrast.

The last two themes have a fixed palette, so the accent/background pickers are hidden for them. Coverage:
`tests/test_premium_themes.py` checks the exact colours, the four options on every page, the dark
`color-scheme` for Obsidian and the text/background contrast ratios.

### Documents and scans

A document row in the client card can carry one scanned copy: «Приложить скан» → the file is stored under
data/documents/ (git-ignored, random file name), metadata in client_document_files; the card then shows the
original name, the size and «Скачать скан / Заменить / Удалить скан». PDF, JPG, PNG and WEBP up to 20 MB;
other types are rejected with a Russian message. Uploads use the raw request body with an X-File-Name header
(no extra Python dependency); downloads are served as an attachment with 
osniff. Nothing about the file is
written to logs.

`	ext
POST   /api/clients/{id}/documents/{document_id}/file   (body = bytes, header X-File-Name)
GET    /api/clients/{id}/documents/{document_id}/file
DELETE /api/clients/{id}/documents/{document_id}/file
`

### Analytics

`/analytics` shows the portfolio for the last 12 months: active policies, premium total and average, open
requests with the conversion to issued, commission (КВ) for the period and its average rate, a month-by-month
premium chart, breakdowns by insurer and by product (policy count, premium, commission, share), and renewals
due in 30/60/90 days. Everything is rendered on the server from
`services/analytics.py`; no external chart library. Tests: `tests/test_analytics.py`.

### Search

The dashboard search box (Ctrl+K) looks through **clients** (name, phone, e-mail, passport with or without
spaces, VIN, plate), **requests** (title) and **policies** (number with or without spaces, insurer) in one
list, grouped by type. Arrow keys move through
the results, Enter opens the first/selected one: a client card, or the request page for a request/policy.
Endpoint: `GET /api/search?q=…`; the client-only `GET /api/clients/search` stays for other screens.

### Closing the CRM

The «Выход» button in the sidebar footer stops the server the same way a normal application closes: the
window says «CRM закрыта», the process exits in about three seconds and the console window from
`start-crm.cmd` closes with it. Nothing keeps running in the background: the only background job (hourly
stale-calculation cleanup) is cancelled on shutdown, and the server waits for requests that are already being
saved before it stops.

If a dialog is open, the button asks first («В открытом окне могут быть несохранённые данные…»), and closing
the browser tab with a dialog open triggers the browser's own “leave page?” prompt. The shutdown endpoint
requires a secret token rendered into the page, so a random website cannot stop the CRM through the browser.

### Backup and one-click start

- The «Резервная копия» button on the dashboard downloads `backup-YYYY-MM-DD.json`: every CRM table in one
  file the owner can keep anywhere (dates as ISO text, money as text, UUIDs as strings, Russian text as is).
  Endpoint: `GET /api/backup.json`; source: `services/backup.py`; tests: `tests/test_backup.py`.
- The «Данные» page (`/settings/data`) restores from such a file. It first shows what the file contains and
  what would be replaced (`POST /api/backup/preview`), and only after an explicit confirmation replaces all
  data (`POST /api/backup/restore`). Before replacing, a safety copy of the current database is written to
  `data/backups/`; the whole restore runs in one transaction, so a failure leaves the data untouched.
  Restoring also works when the live database is empty, which is how a new machine is set up from a backup.
- `start-crm.cmd` starts the PostgreSQL service when it is stopped, then the app on port 8898 and opens the
  browser. The main working copy of the original project uses port 8765, so both can run side by side.

### Offers in Excel

In an open request the button «Скачать в Excel» downloads the request's offers as `offers.csv` (UTF-8 with BOM,
«;» delimiter, Russian decimal comma) — Excel opens it directly. Cells that start with `= + - @` are neutralised.

### Portfolio in Excel

The button «Скачать портфель» on `/clients` downloads `portfolio.zip` with three Excel-ready tables:
`clients.csv` (type, contacts, passport, created), `policies.csv` (insurer, number, status, payment,
premium, dates, vehicle) and `requests.csv` (insurance type, status, channel, dates), plus a short
`README.txt`. Same format as the offers file; a leading `=`/`@` or a sign that is not a phone/number is
neutralised so a cell cannot turn into a formula. Endpoint: `GET /api/export/portfolio.zip`.
Source: `services/portfolio_export.py`, tests: `tests/test_portfolio_export.py`.

### Insurer connectors

`services/connectors/` holds a provider-neutral contract and registry. The only connector today is an
offline **demo** one (off by default, invented prices labelled «(демо)»). Real insurers/aggregators need
the owner's contracts and credentials. A failed calculation is saved as a failed attempt; manual entry of
offers always works. The same saved snapshot is not sent to the same provider twice within 15 minutes.

### Automatic tasks

- policy recorded → «Продление полиса … до …» (30 days before the end date);
- offer handed to the client → «Узнать решение клиента» (due in two days).
- an expiring policy disappears from the dashboard «Скоро истекают» once the same client has a later policy for the same car (same product when there is no car);
- Интеграции → «Создать недостающие задачи на продление» creates renewal tasks for policies recorded earlier (never recreates a task that already existed in any status).
Both tasks are ordinary tasks, idempotent, and never block the action that triggered them (`docs/AUTOMATION_PLAN.md`). Each can be switched off on the Интеграции page.

### Message to the client and AI foundation

- «Сообщение клиенту» in the request form builds a ready text with the current offers (cheapest first) to copy into a messenger: `GET /api/requests/{request_id}/client-message`. It is a local template: no AI, nothing is sent anywhere.
- `services/anonymizer.py` replaces personal data with labels (reversible) — the safety layer for any future external model. Design and rules: `docs/LLM_DESIGN.md`. No external LLM is connected.

## For another developer or AI agent

Start with `docs/AGENT_HANDOFF.md`: owner profile and rules of work, environment, process, business rules,
roadmap status and the next steps. Ideas and open expectations are kept in `docs/WISHLIST.md`.

## Local development

Create a virtual environment and install the project in editable mode:

```powershell
py -3.14 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

After pulling new versions run `pip install -e ".[dev]"` again (new dependencies such as `cryptography`).

Create a local `.env` from `.env.example` and set the PostgreSQL connection string.

Apply migrations:

```powershell
python -m alembic upgrade head
```

Run the application:

```powershell
auto-insurer
```

The application opens the local web UI. The main dashboard is available at `/`, the client workspace at `/clients`, and the sales pipeline at `/pipeline`. Theme preferences are shared across all three pages; the Gloss / Glass theme supports selectable static gradients (no animated background).

Run tests:

```powershell
pytest
```

Run the local API separately during development if needed:

```powershell
uvicorn auto_insurer.api:app --host 127.0.0.1 --port 8765
```

Health check:

```text
http://127.0.0.1:8765/api/health
```

Client API examples:

```text
GET  /api/clients
GET  /api/clients/{id}
POST /api/clients
GET  /api/clients/{id}/documents
POST /api/clients/{id}/documents
PUT  /api/clients/{id}/documents/{document_id}
GET  /api/requests/{id}/documents
PUT  /api/requests/{id}/documents
GET  /api/clients/{id}/addresses
POST /api/clients/{id}/addresses
PUT  /api/clients/{id}/addresses/{address_id}
DELETE /api/clients/{id}/addresses/{address_id}
GET  /api/integrations/dadata/status
GET  /api/integrations/dadata/address?q=...
GET  /api/integrations/dadata/fms-unit?q=...
```

Client addresses are stored as separate historical records, with structured FIAS/KLADR metadata retained when available. Manual entry does not depend on DaData.

Optional local configuration:

```text
AUTO_INSURER_DADATA_ENABLED=true
AUTO_INSURER_DADATA_API_KEY=
```

Keep the DaData key only in the local `.env` file. Never commit real credentials or expose them to browser JavaScript.

Task API examples:

```text
GET  /api/tasks
GET  /api/tasks?status=open&client_id={id}
GET  /api/tasks/{id}
POST /api/tasks
PUT  /api/tasks/{id}
POST /api/tasks/{id}/complete
```

The local API remains the intended integration boundary for n8n and future automation/AI features.

## UI status and next steps

- The dashboard, client workspace, and sales pipeline are usable as the current UI baseline. Theme selection, accent colors, and static background presets are shared across these pages.
- Tasks have their own page (`/tasks`) with filters and actions; the dashboard keeps only the day's overview.
- The whole portfolio is reachable from the sidebar: `/policies` and `/documents` list every policy and document with filters and links into the client card/request; the document scan is downloadable from the list.
- The «Карточки» / «Таблица» view toggle on `/clients` works: the choice is remembered in the browser, and search filters both layouts (an empty result shows «Ничего не найдено»). Behaviour is covered by `tests/test_client_cards_view.py` (needs Node; it runs `tests/js/client_view_harness.js`).
- Continue visual polish incrementally after the current baseline is accepted; keep static backgrounds lightweight and maintain readable contrast in both themes.
- Before testing or continuing development, fetch the latest changes, run `pytest -q`, `python -m ruff check .`, check the relevant JavaScript with `node --check`, and run `git diff --check`. Use an isolated Git worktree for changes; preserve unrelated local edits in the original working directory.
