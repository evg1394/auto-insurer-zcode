from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .db import engine, get_session
from .schemas import (
    ClientCreate,
    ClientPhoneMatch,
    ClientRead,
    ClientRelationshipCreate,
    ClientRelationshipRead,
    ClientUpdate,
)
from .services.clients import (
    add_client_relationship,
    create_client,
    delete_client_relationship,
    find_phone_matches,
    get_client,
    list_client_relationships,
    list_clients,
    update_client,
)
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


@app.get(
    "/api/clients/{client_id}/relationships",
    response_model=list[ClientRelationshipRead],
)
def client_relationships(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientRelationshipRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_relationships(session, client_id)


@app.post(
    "/api/clients/{client_id}/relationships",
    response_model=ClientRelationshipRead,
    status_code=201,
)
def create_client_relationship(
    client_id: UUID,
    data: ClientRelationshipCreate,
    session: Session = Depends(get_session),
) -> ClientRelationshipRead:
    try:
        return add_client_relationship(session, client_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except LookupError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error


@app.delete("/api/clients/{client_id}/relationships/{relationship_id}", status_code=204)
def remove_client_relationship(
    client_id: UUID, relationship_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_client_relationship(session, client_id, relationship_id):
        raise HTTPException(status_code=404, detail="Relationship not found")
