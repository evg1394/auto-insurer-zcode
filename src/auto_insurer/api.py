from fastapi import FastAPI
from sqlalchemy import text

from .config import get_settings
from .db import engine

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Basic application and database health check."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}
