# Документация проекта

Актуальные документы:

- [`README.md`](../README.md) — установка, возможности, релизы;
- [`docs/SESSION_START.md`](SESSION_START.md) — состояние проекта и с чего начинать сессию;
- [`docs/FORK_NOTES.md`](FORK_NOTES.md) — особенности форка, ветки, проверки;
- [`AGENT.md`](../AGENT.md) — обязательные правила разработки;
- [`ARCHITECTURE.md`](../ARCHITECTURE.md) — архитектура;
- [`DATA_MODEL.md`](../DATA_MODEL.md) — модель данных;
- [`TECH_STACK.md`](../TECH_STACK.md) — технологии;
- [`packaging/README.md`](../packaging/README.md) — сборка установщика;
- [Wiki](https://github.com/evg1394/auto-insurer-zcode/wiki) — пользовательская справка.

Лицензии и поддержка:

- [`LICENSE`](../LICENSE) — лицензия MIT на код AutoInsurer CRM;
- [`THIRD-PARTY-LICENSES.txt`](../THIRD-PARTY-LICENSES.txt) — сторонние компоненты и их лицензии;
- [`FUNDING.md`](../FUNDING.md) — как поддержать разработчика (добровольный донат, QR-код).

С 0.2.0 база данных — только SQLite (WAL); PostgreSQL удалён, миграции начинаются с
`alembic/versions/0001_initial.py`.

С 0.3.0 пользовательский интерфейс оперирует только «Задачами»: задачи на оформление полиса (прежние
заявки) и простые задачи (продление, звонок, поздравление, другое) показываются одним списком; доска по
этапам открывается из раздела «Задачи». Хранение прежнее: задачи на оформление — таблица `requests`,
простые задачи — `tasks`.

Исторические документы (не инструкции, оставлены для истории):

- `docs/AGENT_HANDOFF.md` — снимок ТЗ и состояния на 2026-11-13;
- `docs/DEVELOPMENT_CONTEXT.md` — старый журнал до перехода на веб-интерфейс;
- `docs/DEVELOPMENT_LOG_2026-10-*.md`, `docs/DEVELOPMENT_LOG_2026-11-10_CLIENT_CARDS.md` — журнал шагов;
  актуальные записи — в конце журнала `CLIENT_CARDS`;
- `docs/REDESIGN_PLAN.md`, `docs/FORK_BRIEF.md` — ранние планы;
- `docs/TASKS_AND_DASHBOARD.md`, `docs/AUTOMATION_PLAN.md`, `docs/INTEGRATIONS_DESIGN.md`,
  `docs/LLM_DESIGN.md`, `docs/N8N_LLM_SCENARIOS.md` — проектные заметки; текущее состояние — в README,
  Wiki и `SESSION_START`.

Правило: если исторический документ противоречит README/Wiki/SESSION_START, верны актуальные документы.
