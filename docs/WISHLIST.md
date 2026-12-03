# Wishlist (ideas, not active tasks)

Ideas live here until they are promoted to a roadmap stage.

- Authentication and logout (needed before any multi-user or hosted use; the app is single-user and local today).
- Settings page for general preferences (theme defaults, data folders) — merged into the integrations centre for now.
- Visual review of the dashboard sales block and client cards in the Gloss theme and in a narrow PC window (~1000 px).
- Dark (Gloss) theme and narrow-screen review of the integrations page. (Policy form, client card and all dialogs are reviewed in steps 26–27; the pages «Полисы», «Документы» и «Задачи» exist since steps 54–57.)
- **Диаграмма Ганта для задач** — сделана в шагах 91–97: шкала «Дни / Недели / Месяцы», полоски от `start_date` до `due_date` с точностью до дня, даты на полосках, цвета по статусу и просрочке, «Раньше / Сегодня / Позже», фильтр «Все / Закрытые / В работе / Открытые», меню действий по клику, перетаскивание полоски и её краёв с шагом в один день, автосдвиг последователей; задача в работе с просрочкой растягивается до сегодня; зависимости «начало не раньше срока предшественника» со стрелками и режимом «Связать». Осталось на потом: вехи и группировка по клиенту/заявке/полису. История: в исходном репозитории `evg1394/auto-insurer` это issue #2.

- From the СекретарЪ feature list: document recognition from photo (done as local OCR, steps 79–83), import of renewals from insurer cabinets, Excel export of calculations (done for one request's offers: button «Скачать в Excel»; the whole-portfolio export is done too — «Скачать портфель» on `/clients`, 2026-11-14), text commercial offer from a template, comments/attachments on a calculation, sales-contract template, kanban (done, step 89), portfolio analytics.
- **Интеграции со страховыми — только по API**, когда появятся ключи и документация. Браузерное расширение
  удалено 2026-12-03: у каждого агрегатора своя вёрстка, поддержка съедала ресурс. До этого — ручной ввод
  и текущий слой коннекторов.

## Waiting for the owner (blocked, not forgotten)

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
