# Wishlist (ideas, not active tasks)

Ideas live here until they are promoted to a roadmap stage.

- Authentication and logout (needed before any multi-user or hosted use; the app is single-user and local today).
- Settings page for general preferences (theme defaults, data folders) — merged into the integrations centre for now.
- Visual review of the dashboard sales block and client cards in the Gloss theme and in a narrow PC window (~1000 px).
- Dark (Gloss) theme and narrow-screen review of the integrations page. (Policy form, client card and all dialogs are reviewed in steps 26–27; the pages «Полисы», «Документы» и «Задачи» exist since steps 54–57.)
- **Диаграмма Ганта для задач** — сделана в шагах 91–97: шкала «Дни / Недели / Месяцы», полоски от `start_date` до `due_date` с точностью до дня, даты на полосках, цвета по статусу и просрочке, «Раньше / Сегодня / Позже», фильтр «Все / Закрытые / В работе / Открытые», меню действий по клику, перетаскивание полоски и её краёв с шагом в один день, автосдвиг последователей; задача в работе с просрочкой растягивается до сегодня; зависимости «начало не раньше срока предшественника» со стрелками и режимом «Связать». Осталось на потом: вехи и группировка по клиенту/заявке/полису. История: в исходном репозитории `evg1394/auto-insurer` это issue #2.

- From the СекретарЪ feature list: document recognition from photo, import of renewals from insurer cabinets, Excel export of calculations (done for one request's offers: button «Скачать в Excel»; the whole-portfolio export is done too — «Скачать портфель» on `/clients`, 2026-11-14), text commercial offer from a template, comments/attachments on a calculation, sales-contract template, kanban (done, step 89), portfolio analytics.
- НЭП adapter (`extension/adapters/elpolis.js`) is written and tested on a practice page; still open: collect prices from the results page (needs a structure dump of it), engine power, previous policy, insurer choice, check on the live site with the owner.
- **Direction change (owner, 2026-11-14): Pampadu is deprioritised ("very crooked connector"); the target is НЭП — https://el-polis.ru/agent#/product/osago. Needs a structure dump of its OSAGO form and results page from the owner (extension → «Снять структуру этой страницы»). I cannot open that site myself (login, and the fetch tool is refused).**
- **Pampadu adapter bug (parked) (owner report 2026-11-13, low priority):** the yellow banner «форма заполнена… Не удалось заполнить: цель использования; дата начала действия; марка; модель; год выпуска; VIN; серия и номер СТС; дата выдачи СТС; телефон» appeared on `https://agents.pampadu.ru/app/dashboard`, although the owner started from `/app/insurance/osago/form`. Likely causes: the site redirects the form URL to the dashboard (or the SPA renders the form later), and the adapter ran on a page that was not the form (it only waited for a «Фамилия» field, which can match elsewhere). Fix idea: fill only when the URL is the form AND the vehicle fields exist; otherwise keep waiting and say «откройте форму». Needs a fresh structure dump taken on the real form page.
- Pampadu adapter: collect prices from the results page (needs a structure dump of that page), fill engine power / previous policy / policy term, verify on the live site with the owner.
- Extension: automatic update/packaging, store publication, per-site health check («адаптер сломался»).

## Waiting for the owner (blocked, not forgotten)

- The 2–3 insurer/aggregator sites used most often (and a «page structure» dump from each calculation page) — needed to write real extension adapters.

- Real insurer / aggregator access (contracts, personal-account logins or API keys) — needed before any real calculation connector.
- Decision whether and which external LLM may ever receive client data (the design will default to «off» and anonymised).
- Real-browser check of: automatic tasks, the new policy form (number later, autofill), DaData outage notes.

## n8n и LLM — сценарии (план, не реализовано)

Подробный разбор и порядок внедрения: `docs/N8N_LLM_SCENARIOS.md`.

- **n8n, первая очередь:** утренняя сводка задач/просрочек/продлений в Telegram; ежедневная проверка
  полисов 60/30/14; автоматическая резервная копия в облако; недельный отчёт в чат.
- **n8n, вторая очередь:** заявка с формы сайта (webhook → клиент → заявка), календарь задач, документы из
  почты, эскалация просрочек, сообщения клиенту по шаблону.
- **LLM:** черновики сообщений (продление, документы, оплата), сводка «перед звонком», проверка полноты
  заявки, приоритет продлений с объяснением, классификация входящих, итог звонка; разбор сканов — только на
  этапе OCR.
- **Условия:** сначала API-токен, журнал событий и идемпотентность; n8n локально; внешняя LLM — только с
  явного разрешения владельца, по умолчанию локальная модель; любые сообщения и изменения — после
  подтверждения агентом; аудит каждого действия.
