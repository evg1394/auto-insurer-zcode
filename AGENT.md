# Project Context: AutoInsurer CRM (fork)

Локальная CRM страхового агента. Однопользовательская, работает на компьютере владельца, интерфейс — в
браузере. Репозиторий форка: `D:\AutoInsurer\auto-insurer-zcode`, ветка `fork-main`, GitHub
`evg1394/auto-insurer-zcode`. Основная копия `D:\AutoInsurer\auto-insurer-fork` не трогается, upstream не
мержится.

## Tech Stack

- **Backend:** Python 3.14, FastAPI, SQLite (WAL), SQLAlchemy 2 (ORM), Alembic, Jinja2, Pydantic 2.
- **Frontend:** Vanilla JavaScript (ES6+, классические IIFE-скрипты без сборщика), семантический HTML5,
  CSS3 с переменными. React/Vue/Webpack/Vite не используются.
- **Automation / Dev:** Windows Batch (`start-crm.cmd`) для запуска из исходников и Windows-установщик
  (`packaging/`) для обычного пользователя; pytest, Ruff и `node --check`; GitHub Actions (`ci.yml`) на push.
- **n8n:** в поставку не входит. CRM даёт локальный API и токен; установка n8n — отдельно по Wiki.
- **Тесты:** pytest, отдельные JS-проверки через Node. Полный прогон — с `PYTHONUTF8=1`.

## Architecture & Conventions

- **Структура backend:** плоская, без каталога `routers/`:
  - `src/auto_insurer/api.py` — JSON API (`/api/...`);
  - `src/auto_insurer/web.py` — HTML-страницы (Jinja2), редиректы, 404;
  - `src/auto_insurer/services/` — бизнес-логика (клиенты, заявки, полисы, задачи, импорт, аналитика);
  - `src/auto_insurer/models.py` — таблицы SQLAlchemy;
  - `src/auto_insurer/schemas.py` — Pydantic-схемы и валидация;
  - `src/auto_insurer/main.py` — запуск uvicorn, открытие браузера и токен выхода;
  - `alembic/versions/` — миграции;
  - `src/auto_insurer/web/templates/` — страницы Jinja2;
  - `src/auto_insurer/web/static/` — `app.css` и скрипты страниц.
- **API Style:** RESTful JSON. Ошибки — через `HTTPException`, в теле `{"detail": "описание"}`. Ошибки
  валидации FastAPI (422) остаются стандартными; на фронтенде разбирать и `detail`-строку, и массив.
- **Frontend Style:** каждый самостоятельный скрипт — IIFE, общение с сервером только через `fetch` с
  проверкой `response.ok` и показом русского текста ошибки. Стили — в `app.css` с CSS-переменными; новые
  inline-стили не добавлять. Шаблоны наследуют общий каркас вручную (sidebar, theme panel, shutdown token).
- **Темы:** `data-theme` на `<html>`, переменные `--bg`, `--surface`, `--border`, `--text`, `--muted`,
  `--accent`. Новые элементы проверять в Standard, «Тихий люкс», «Обсидиан и шампань».
- **Кэш статики:** у JS/CSS в шаблонах есть `?v=ГГГГММДД-N`. При изменении файла обязательно поднять версию
  во всех шаблонах и обновить тесты, которые её проверяют.
- **Batch Scripts:** `start-crm.cmd` — `@echo off`, проверка `.venv`, миграции,
  запуск через `.venv\Scripts\python.exe`, `pause` при ошибке. Активация venv не обязательна: скрипт
  вызывает интерпретатор напрямую. Новые `.cmd` — в том же стиле.

## Domain Invariants

- Статусы заявок: `draft`, `awaiting_documents`, `calculating`, `quote_sent`, `underwriting`,
  `awaiting_payment`, `issued`, `refused`, `cancelled`, `won`. Подписи и активные/терминальные наборы — только в
  `services/request_statuses.py`; не дублировать их в JS и шаблонах.
- Полис выпускается только записью полиса; из `issued` допустима только отмена.
- У заявки одна автоматическая задача «следующее действие»: она меняется при смене этапа, а не создаётся
  второй раз; задача по продлению — за 60 дней до окончания полиса.
- Импорт клиентов/задач/сделок — стандартная библиотека (CSV + XLSX), без openpyxl/pandas.
- Внешние LLM и мессенджеры по умолчанию выключены; любые автоматические действия — с подтверждением
  агентом. n8n не входит в установщик; его подключение — только через API-токен и Wiki.

## Workflow & Verification

```powershell
cd D:\AutoInsurer\auto-insurer-zcode
$env:PYTHONUTF8='1'
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
foreach ($f in Get-ChildItem src\auto_insurer\web\static\*.js, tests\js\*.js) { node --check $f.FullName }
git diff --check
```

- Изменения — в отдельной ветке, после зелёных проверок слияние в `fork-main` через `--no-ff`, push,
  затем `gh run watch` до успешного CI. Владельцу — отчёт на русском.
- Новые миграции: `alembic upgrade head`; `start-crm.cmd` применяет их автоматически. Миграции пишутся
  под SQLite (в `alembic/env.py` включён `render_as_batch`).
- Тесты базы создают временные SQLite-файлы в `tmp_path`; рабочую базу `data/auto_insurer.db` не трогать.
- Тесты и проверки не должны зависеть от сети, внешних LLM и n8n.

## Agent Rules (Strict)

1. Перед созданием файла проверить структуру и существующие сервисы — не дублировать утилиты и логику.
2. Писать лаконично, без комментариев к очевидным строкам; комментарии — только для неочевидных решений.
3. При изменении схемы БД всегда создавать Alembic-миграцию с рабочим `downgrade`, обновлять тесты и
   напоминать владельцу про `alembic upgrade head` / перезапуск `start-crm.cmd`.
4. Не переписывать фронтенд на React/Vue и не добавлять сборщики (Webpack/Vite), если об этом прямо не
   попросили. Не добавлять зависимости без явной необходимости и согласования.
5. Не трогать `D:\AutoInsurer\auto-insurer-fork`, не мержить upstream и не пушить в чужие ветки.
6. Не редактировать UTF-8 файлы через PowerShell `Get-Content`/`Set-Content` — использовать write/edit
   инструменты или Python с `encoding="utf-8"`; иначе появляются BOM и mojibake.
7. Весь пользовательский текст — на русском; названия статусов, кнопок и ошибок должны совпадать с
   существующим словарём.
8. Любое изменение JS/CSS сопровождать подъёмом `?v=` и проверкой в браузере на 1400 px и в узком окне ПК
   (~1000–1100 px). Телефон и планшет — не целевые устройства: CRM работает локально на компьютере, поэтому
   ширина 390 px не требуется.
9. Не выполнять разрушительные операции с рабочей БД; для проверок — только временная SQLite-база.
10. Не отправлять данные клиентов во внешние сервисы и не включать LLM/n8n по умолчанию.
11. Перед финальным ответом прогонять полный набор проверок; падение только известного
    environment-only теста допустимо, новые падения — нет.
12. Документация: обновлять `docs/SESSION_START.md`, `docs/FORK_NOTES.md` и журнал разработки; README —
    на русском.

## Context Routing & Extensions (Token Economy)

- **Не сканировать весь репозиторий при старте:** читать только файлы под текущую задачу.
- **Справочники (открывать только при изменении соответствующей области):**
  - `ARCHITECTURE.md` и `DATA_MODEL.md` — при изменении моделей, связей и миграций;
  - `AI_ARCHITECTURE.md` — при работе с опциональным ИИ-ассистентом;
  - `docs/SESSION_START.md` и `docs/FORK_NOTES.md` — в начале/конце сессии для синхронизации контекста форка;
  - `extension/` и PySide6-интерфейс **удалены** (2026-12-03): расширение не развиваем, интеграции со
    страховыми — только по API, когда появятся ключи и документация.
