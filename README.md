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

Run the desktop shell:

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

The first migration is intentionally minimal. The next database migration will introduce the actual CRM domain tables after the Python models are implemented and reviewed.
