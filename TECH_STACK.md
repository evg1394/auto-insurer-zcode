# Auto Insurer CRM — Technical Stack

> **Актуально на 2026-12-09.** Python 3.14, FastAPI, SQLAlchemy 2, SQLite (WAL) по умолчанию / PostgreSQL
> опционально, Jinja2 + vanilla JS. Приложение и зависимости входят в установщик; n8n отдельно и в поставку
> не входит. Подробности — `README.md`, `packaging/README.md`, Wiki.

## 1. Target platform

- Windows desktop application.
- Single local user.
- No Docker.
- No cloud-hosted CRM server.
- SQLite (WAL) is the default local database file; PostgreSQL can run locally as a Windows service when configured.

The application should feel like a normal Windows program. The user should not need to operate a database server, Python, or a web server manually.

## 2. Application language

Python 3.x.

Reasons:

- strong ecosystem for PostgreSQL;
- mature automation/browser tooling;
- straightforward n8n/local HTTP integration;
- suitable libraries for document handling and future AI integrations;
- easy development and testing on Windows.

## 3. UI

Local web UI: Jinja2 templates, semantic HTML, CSS variables and vanilla JavaScript (no bundler).

The application is a local Windows CRM that opens in the owner's browser; phone and tablet are not targets.

Initial UI priorities:

1. clients;
2. requests;
3. policies;
4. renewals;
5. tasks/calendar;
6. documents;
7. contextual AI panel later.

## 4. Database

SQLite (WAL) file by default; PostgreSQL is supported optionally through `AUTO_INSURER_DATABASE_URL`.

By default the application uses a local SQLite file created on first start; a PostgreSQL instance can be configured instead.

Potential PostgreSQL features:

- JSONB for evolving product/provider data;
- transactions;
- robust concurrent access;
- full-text search where useful;
- pgvector later for semantic search/RAG.

`pgvector` is not an MVP dependency.

## 5. ORM and migrations

SQLAlchemy 2.x for the data-access layer.

Alembic for schema migrations.

The application must not scatter raw SQL throughout UI code. Database operations belong in repositories/services/domain layers.

Raw SQL remains allowed for performance-critical or PostgreSQL-specific queries where it is clearer than ORM code.

## 6. Application architecture

Preferred high-level structure:

```text
Presentation (Jinja2 templates + vanilla JS)
        │
Application services / use cases
        │
Domain model
        │
Repositories / data access
        │
SQLite (WAL) / PostgreSQL
```

Integrations sit beside the application layer:

```text
                    ┌── n8n / HTTP API
                    ├── AI provider
Application services ├── browser automation
                    └── messaging integrations
```

The UI must not directly manipulate database tables.

## 7. Local HTTP API

FastAPI is the preferred framework for the local API.

Default binding:

`127.0.0.1` only.

The API will provide stable business operations for n8n, future AI tooling, and selected local integrations.

Example conceptual endpoints:

- `/api/clients`
- `/api/requests`
- `/api/policies`
- `/api/renewals`
- `/api/tasks`
- `/api/events`

The exact REST contract will be defined separately after the first domain services exist.

## 8. n8n integration

n8n remains a separate local process and uses the CRM's HTTP API for core business operations.

Direct PostgreSQL access from n8n is permitted only for carefully controlled reporting/integration workflows where appropriate. Core business logic must not be duplicated in arbitrary n8n SQL nodes.

## 9. Browser automation

Not used: the browser extension was removed on 2026-12-03. Insurer integrations are planned only through
provider APIs, isolated behind provider-specific connectors (`services/connectors/`).

## 10. AI layer

AI is optional.

The application defines a provider abstraction so the CRM can later support:

- cloud LLM APIs;
- other compatible API providers;
- a future local model.

AI interacts with CRM data through application tools/services, not unrestricted SQL.

Future semantic search may use PostgreSQL + pgvector.

## 11. Document storage

Binary documents are stored on the local filesystem, not in PostgreSQL by default.

PostgreSQL stores:

- metadata;
- associations;
- relative storage path;
- file hash;
- timestamps.

The storage layer must provide a stable abstraction so the physical document directory can be changed later without changing business logic.

## 12. Configuration and secrets

Application configuration should be stored outside the program installation directory.

Secrets such as API keys and provider credentials must not be stored in Git or ordinary business records.

A dedicated local secret/config mechanism will be selected during implementation. The initial implementation should favor a simple Windows-appropriate solution.

## 13. Logging

Use Python's standard logging facilities initially.

Logs should be written to the application-data directory and support at least:

- application startup/shutdown;
- database connection problems;
- API errors;
- integration errors;
- browser automation errors;
- important background job failures.

Sensitive client data and credentials must not be written to logs by default.

## 14. Packaging

The target is a normal Windows installer.

Preferred application packaging approach: PyInstaller or an equivalent mature Python application bundler.

The final installer should eventually be able to install/configure:

- CRM executable;
- required Python runtime components bundled with the executable;
- application directories;
- PostgreSQL dependency/database setup;
- optional local services/components.

The exact installer technology is deferred until the application has a working MVP.

## 15. Testing

Initial testing layers:

- unit tests for domain/application services;
- repository/database integration tests against PostgreSQL;
- API tests;
- selected UI smoke tests;
- provider integration tests where practical.

The project should use pytest.

## 16. Development environment

Development should remain simple:

```text
Git
Python
SQLite (WAL) / PostgreSQL
IDE/editor
n8n (when integration work is needed)
```

Docker is deliberately excluded from the standard development workflow.

## 17. Backup and restore

The application must eventually provide a simple user-facing backup/restore mechanism.

Backups should cover:

- database file (SQLite; or a PostgreSQL backup);
- document files;
- application configuration needed to restore the installation.

A database backup without the associated document directory is not considered a complete CRM backup.

## 18. Implementation order

1. Project skeleton and development tooling.
2. Database schema and Alembic migrations.
3. Core domain tables.
4. Client CRUD.
5. Request/participant/object workflow.
6. Policies and renewals.
7. Tasks and documents.
8. Local HTTP API.
9. n8n integration.
10. Browser/provider integrations.
11. AI assistant.
12. pgvector/RAG.
13. Packaging and installer hardening.

Each stage must remain runnable before the next one begins.
