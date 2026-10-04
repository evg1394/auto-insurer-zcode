# Auto Insurer CRM

Local-first desktop CRM for an insurance agent.

## Current foundation

- Python 3.12+
- PySide6 desktop UI
- PostgreSQL
- SQLAlchemy 2.x
- Alembic migrations
- FastAPI local API
- n8n integration boundary reserved for the local API

## Current vertical slice: clients

The current development milestone implements the first end-to-end CRM feature:

- `clients` and `client_contacts` PostgreSQL tables;
- SQLAlchemy ORM models;
- client create/list/read service functions;
- FastAPI endpoints for clients;
- a desktop client list;
- a simple "New client" dialog.

## Local development

Create a virtual environment and install the project in editable mode:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

Create a local `.env` from `.env.example` and set the PostgreSQL connection string.

Apply migrations:

```powershell
alembic upgrade head
```

Run the desktop application:

```powershell
auto-insurer
```

Run the local API during development:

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
```

The desktop UI currently uses the application service layer directly. The local API is the integration boundary intended for n8n and future external/local automation.
