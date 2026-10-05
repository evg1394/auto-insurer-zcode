from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .db import engine, get_session
from .schemas import ClientCreate, ClientPhoneMatch, ClientRead, ClientUpdate
from .services.clients import create_client, find_phone_matches, get_client, list_clients, update_client
from .web import WEB_DIR, router as web_router

settings = get_settings()
app = FastAPI(title=settings.app_name, version="0.1.0")
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")
app.include_router(web_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Basic application and database health check."""
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.get("/api/clients", response_model=list[ClientRead])
def clients(
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list:
    return list_clients(session, limit=limit)


@app.get("/api/clients/phone-matches", response_model=list[ClientPhoneMatch])
def phone_matches(
    q: str = Query(min_length=4, max_length=11),
    exclude_client_id: UUID | None = None,
    session: Session = Depends(get_session),
) -> list[ClientPhoneMatch]:
    return find_phone_matches(session, q, exclude_client_id=exclude_client_id)


@app.get("/api/clients/{client_id}", response_model=ClientRead)
def client(client_id: UUID, session: Session = Depends(get_session)) -> object:
    result = get_client(session, client_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.post("/api/clients", response_model=ClientRead, status_code=201)
def create_client_endpoint(
    data: ClientCreate, session: Session = Depends(get_session)
) -> object:
    return create_client(session, data)


@app.put("/api/clients/{client_id}", response_model=ClientRead)
def update_client_endpoint(
    client_id: UUID, data: ClientUpdate, session: Session = Depends(get_session)
) -> object:
    result = update_client(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result
