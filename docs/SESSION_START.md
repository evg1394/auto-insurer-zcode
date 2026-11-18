# Продолжение работы — краткий старт

Проект: **AutoInsurer CRM** — локальная CRM страхового агента (Windows, один пользователь, все данные на
его ПК). Владелец не программист: важны результат и простые отчёты на русском.

## Где работаем

- Папка: `D:\AutoInsurer\fork-auto-insurer` (свои `.venv` и `.env`).
- GitHub: `evg1394/auto-insurer-fork`, ветка `fork-main`.
- **Не трогать** `D:\AutoInsurer\auto-insurer` и не мержить исходный репозиторий.
- Перед началом прочитать: `AGENT.md`, `docs/FORK_NOTES.md`, последние 2–3 шага
  `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md`.

## Состояние на 2026-11-19

- Ревизия БД: **0035_request_stages** (`start-crm.cmd` применяет миграции сам).
- Полный прогон: **541 тест проходит**, 1 известное падение только из-за кодировки консоли
  (`tests/test_request_status_history.py::test_migration_chain_renders_offline_sql`), Ruff и `node --check`
  чистые, CI зелёный.
- Готово (шаги 32–57):
  - клиенты, карточка 360° (`/clients/<id>`), документы, ВУ, автомобили, связи;
  - заявки: 8 статусов, отдельная страница `/requests/<id>`, снимки, расчёты, предложения, полисы;
  - задачи: страница `/tasks`, автозадачи по заявкам, продление за 60 дней, «Взять в работу/Отменить»;
  - полисы: каталог, боковая карточка, страница **«Продления» 60/30/14**, продление в 1 клик;
  - **импорт клиентов/задач из CSV/XLSX** (`/settings/import`): настройка колонок, дубликаты, предпросмотр;
  - темы, аналитика, поиск, бэкап, README на русском, `AGENT.md`.
- Планы n8n/LLM записаны в `docs/N8N_LLM_SCENARIOS.md` и `docs/WISHLIST.md`; **в коде не реализованы**.

## Что дальше

1. **Этап 4:** заметки агента в карточке клиента и шаблоны сообщений; редактирование блоков 360° в
   мини-панелях.
2. Опционально: сохранение профилей сопоставления колонок импорта (чтобы не настраивать один формат дважды).
3. n8n/LLM — только после решения владельца о канале/модели; OCR — не начинать без отдельного согласия.

## Правила работы

- Одна задача = ветка `feature/<имя>` → проверки → merge `--no-ff` в `fork-main` → push → дождаться CI →
  шаг в журнале разработки → отчёт владельцу на русском.
- Новые зависимости не добавлять без необходимости и согласования; импорт — только stdlib.
- Меняешь JS/CSS — подними `?v=` во всех шаблонах и обнови тесты.
- Меняешь схему БД — Alembic-миграция с `downgrade`, тесты, напоминание про `alembic upgrade head` и
  перезапуск `start-crm.cmd`.
- Не редактировать UTF-8 через PowerShell `Get-Content/Set-Content`: только write/edit или Python UTF-8.
- Тесты и UI-проверки — на одноразовой схеме `check_<n>`, рабочую БД владельца не трогать.
- Внешние LLM/мессенджеры по умолчанию выключены; данные клиентов наружу не отправлять.
- Уже решено, не переспрашивать: финальные статусы «Отклонена агентом»/«Отменена клиентом»; одна автозадача
  на заявку; продления 60/30/14; клиентская карточка как в референсе; импорт без openpyxl.

## Команды

```powershell
cd D:\AutoInsurer\fork-auto-insurer
$env:PYTHONUTF8='1'
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js) { node --check $f.FullName }
git diff --check
```

Запуск CRM: `.\start-crm.cmd`, адрес **http://127.0.0.1:8898**.

Временная схема для UI-проверки:

```powershell
# psql: create schema check_N;
$env:AUTO_INSURER_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/auto_insurer?options=-csearch_path%%3Dcheck_N'
.\.venv\Scripts\python -m alembic upgrade head
$env:AUTO_INSURER_DATABASE_URL='postgresql+psycopg://USER:PASSWORD@127.0.0.1:5432/auto_insurer?options=-csearch_path%3Dcheck_N'
.\.venv\Scripts\python -m uvicorn auto_insurer.api:app --port 8899
```

## Что нужно от владельца (открытые вопросы)

- Где будет работать n8n и какие каналы нужны первыми (Telegram/WhatsApp/e-mail).
- Разрешает ли внешнюю LLM или только локальную.
- Проверка импорта на реальном файле из старой CRM (формат колонок).
