import asyncio
import base64
import logging
import secrets
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any
from urllib.parse import unquote
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import get_settings
from .db import SessionLocal, engine, get_session
from .schemas import (
    CalculationAttemptCreate,
    CalculationAttemptRead,
    ClientAddressCreate,
    ClientAddressRead,
    ClientCreate,
    ClientDocumentCreate,
    ClientDocumentFileRead,
    ClientDocumentRead,
    ClientHistoryEntryRead,
    ClientNoteCreate,
    ClientNoteRead,
    ClientNoteUpdate,
    ClientObjectCreate,
    ClientObjectRead,
    ClientPhoneMatch,
    ClientPolicyRead,
    ClientRead,
    ClientRelationshipCreate,
    ClientRelationshipRead,
    ClientsDeleteRequest,
    ClientSearchResult,
    ClientStatsRead,
    ClientUpdate,
    ComposeMessageRead,
    ComposeMessageRequest,
    DriverLicenseCreate,
    DriverLicenseRead,
    ExternalPolicyCreate,
    ImportProfileCreate,
    ImportProfileRead,
    ImportProfileUpdate,
    InsuranceQuoteCreate,
    InsuranceQuoteRead,
    InsuranceQuoteSentUpdate,
    InsuranceQuoteStatusUpdate,
    InsuranceRequestCreate,
    InsuranceRequestRead,
    InsuranceRequestUpdate,
    IssuedPolicyCreate,
    IssuedPolicyRead,
    IssuedPolicyUpdate,
    MaintenanceConfirm,
    MessageTemplateCreate,
    MessageTemplateRead,
    MessageTemplateUpdate,
    PolicyEdit,
    RefusalReasonCreate,
    RefusalReasonRead,
    RefusalReasonUpdate,
    RequestBoardRead,
    RequestDataSnapshotRead,
    RequestDocumentOptionRead,
    RequestDocumentSelectionUpdate,
    RequestFullSave,
    RequestObjectCreate,
    RequestObjectRead,
    RequestParticipantCreate,
    RequestParticipantRead,
    RequestRefusalUpdate,
    RequestStatusHistoryRead,
    ResetEverythingRequest,
    SearchResultRead,
    SentMessageCreate,
    SentMessageRead,
    TaskCompleteResult,
    TaskCreate,
    TaskDependenciesRead,
    TaskDependenciesUpdate,
    TaskRead,
    TaskScheduleUpdate,
    TaskUpdate,
    VehicleCreate,
    VehicleRead,
    VehicleSearchResult,
)
from .services import api_access as api_access_service
from .services import automation as automation_service
from .services import automation_feeds as automation_feeds_service
from .services import document_files, ocr_documents, ocr_engine
from .services import idempotency as idempotency_service
from .services import imports as import_service
from .services import integrations as integrations_service
from .services.activity import list_events, serialize_event
from .services.backup import (
    DEFAULT_SAFETY_DIR,
    BackupError,
    backup_bytes,
    backup_file_name,
    preview_backup,
    restore_backup,
)
from .services.backup_archive import (
    archive_preview,
    build_archive,
    restore_archive,
)
from .services.backup_archive import (
    backup_file_name as archive_file_name,
)
from .services.calculation_runner import (
    ConnectorNotFound,
    ConnectorUnavailable,
    run_connector_calculation,
)
from .services.calculations import (
    QuoteStateError,
    create_calculation_attempt,
    create_quote,
    list_calculation_attempts,
    list_request_quotes,
    mark_quote_sent,
    update_quote_status,
)
from .services.client_addresses import (
    create_client_address,
    delete_client_address,
    list_client_addresses,
    update_client_address,
)
from .services.client_card import list_client_history, list_client_policies
from .services.client_documents import (
    create_client_document,
    list_client_documents,
    update_client_document,
)
from .services.client_messages import get_request_client_message
from .services.client_notes import (
    create_client_note,
    delete_client_note,
    list_client_notes,
    update_client_note,
)
from .services.client_objects import (
    create_client_object,
    delete_client_object,
    list_client_objects,
    update_client_object,
)
from .services.client_stats import client_stats
from .services.clients import (
    add_client_relationship,
    archive_client,
    create_client,
    delete_client_relationship,
    find_phone_matches,
    get_client,
    list_archived_clients,
    list_client_relationships,
    list_clients,
    restore_client,
    search_clients,
    update_client,
)
from .services.clients_export import (
    build_clients_csv,
    build_clients_xlsx,
    collect_client_rows,
    export_file_name,
)
from .services.connectors import CONNECTORS
from .services.dadata import (
    DaDataUnavailable,
    suggest_addresses,
    suggest_countries,
    suggest_fms_units,
)
from .services.daily_summary import build_daily_summary
from .services.driver_licenses import (
    create_driver_license,
    delete_driver_license,
    get_driver_license,
    list_driver_licenses,
    update_driver_license,
)
from .services.import_profiles import (
    create_import_profile,
    delete_import_profile,
    list_import_profiles,
    update_import_profile,
)
from .services.issued_policies import (
    create_client_policy,
    create_issued_policy,
    delete_policy,
    list_request_policies,
    update_issued_policy,
    update_policy,
)
from .services.maintenance import (
    CONFIRM_PHRASE,
    MaintenanceError,
    delete_all_documents,
    delete_all_requests,
    delete_all_tasks,
    delete_clients,
    reset_all,
)
from .services.message_templates import (
    compose_message,
    create_template,
    delete_template,
    list_templates,
    log_sent_message,
    update_template,
)
from .services.offers_export import get_request_offers_csv
from .services.portfolio_export import build_portfolio_zip
from .services.refusal_reasons import (
    create_refusal_reason,
    delete_refusal_reason,
    list_refusal_reasons,
    update_refusal_reason,
)
from .services.renewals import get_policy_detail, renew_policy
from .services.request_documents import (
    list_request_document_options,
    replace_request_document_selections,
)
from .services.requests import (
    RequestStatusError,
    add_request_object,
    add_request_participant,
    board_requests,
    create_request,
    create_request_snapshot,
    delete_request,
    get_request,
    list_request_snapshots,
    list_requests,
    remove_request_object,
    remove_request_participant,
    save_request_full,
    set_request_refusal,
    update_request,
)
from .services.search import search_everything
from .services.stale_calculations import cleanup_stale_calculations
from .services.status_history import list_status_history
from .services.storage import cleanup_garbage, storage_overview
from .services.task_dependencies import list_dependencies, set_dependencies
from .services.tasks import (
    complete_task,
    create_task,
    delete_task,
    dismiss_task,
    get_task,
    list_tasks,
    reschedule_task,
    start_task,
    update_task,
)
from .services.trash import ENTITY_LABELS, list_deleted, purge_item, restore_item
from .services.updates import check_for_update
from .services.vehicle_catalog import VehicleCatalogUnavailable, get_vehicle_catalog
from .services.vehicles import (
    archive_vehicle,
    create_client_vehicle,
    link_existing_vehicle,
    list_client_vehicles,
    search_vehicles,
    unlink_client_vehicle,
    update_vehicle,
)
from .version import __version__
from .web import WEB_DIR
from .web import router as web_router

settings = get_settings()
_stale_cleanup_task: asyncio.Task | None = None
_ocr_warmup_task: asyncio.Task | None = None


async def _read_limited_body(request: Request, max_bytes: int, message: str) -> bytes:
    """Read the raw request body while enforcing the limit even without a trustworthy Content-Length."""
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > max_bytes:
        raise HTTPException(status_code=413, detail=message)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > max_bytes:
            raise HTTPException(status_code=413, detail=message)
        chunks.append(chunk)
    return b"".join(chunks)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _stale_cleanup_task
    if _stale_cleanup_task is None or _stale_cleanup_task.done():
        _stale_cleanup_task = asyncio.create_task(_stale_calculation_cleanup_loop())
    global _ocr_warmup_task
    if settings.ocr_enabled and (_ocr_warmup_task is None or _ocr_warmup_task.done()):
        # Load the OCR models in the background: the pages must open at once, and a missing extra
        # must never stop the CRM. The first recognition waits for the engine itself.
        _ocr_warmup_task = asyncio.create_task(asyncio.to_thread(ocr_engine.warm_up))
    try:
        yield
    finally:
        if _stale_cleanup_task is not None:
            _stale_cleanup_task.cancel()
            try:
                await _stale_cleanup_task
            except asyncio.CancelledError:
                pass
            _stale_cleanup_task = None


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(WEB_DIR / "static")), name="static")
app.include_router(web_router)

IDEMPOTENT_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
IDEMPOTENCY_MAX_RESPONSE_BYTES = 512 * 1024
_idempotency_locks: dict[str, asyncio.Lock] = {}
LOCAL_CLIENT_HOSTS = {"127.0.0.1", "::1", "::ffff:127.0.0.1", "testclient"}
LOCAL_HOST_NAMES = {"127.0.0.1", "localhost", "::1", "testserver", "testclient"}
UI_TOKEN_REQUIRED_PREFIXES = (
    "/api/backup", "/api/maintenance", "/api/integrations",
    "/api/automation/renewal-backfill",
)


@app.middleware("http")
async def idempotency_middleware(request: Request, call_next):
    """Replay the first successful answer when n8n retries a write with the same Idempotency-Key."""
    key = idempotency_service.normalize_key(request.headers.get("Idempotency-Key"))
    if (
        key is None
        or request.method not in IDEMPOTENT_METHODS
        or not request.url.path.startswith("/api/")
    ):
        return await call_next(request)
    lock = _idempotency_locks.setdefault(key, asyncio.Lock())
    async with lock:
        with SessionLocal() as session:
            try:
                stored = idempotency_service.find(
                    session, key, method=request.method, path=request.url.path
                )
            except idempotency_service.KeyReuse as error:
                return JSONResponse({"detail": str(error)}, status_code=409)
        if stored is not None:
            return Response(
                content=stored.body,
                status_code=stored.status_code,
                media_type=stored.content_type,
                headers={"Idempotent-Replay": "true"},
            )
        response = await call_next(request)
        if not 200 <= response.status_code < 300:
            return response
        content_type = response.headers.get("content-type", "")
        if response.status_code == 204:
            body = b""
        else:
            if "json" not in content_type.lower():
                return response
            declared = response.headers.get("content-length")
            if (
                not declared
                or not declared.isdigit()
                or int(declared) > IDEMPOTENCY_MAX_RESPONSE_BYTES
            ):
                return response
            body = b"".join([chunk async for chunk in response.body_iterator])
            if len(body) > IDEMPOTENCY_MAX_RESPONSE_BYTES:
                headers = {
                    name: value for name, value in response.headers.items()
                    if name.lower() != "content-length"
                }
                return Response(
                    content=body,
                    status_code=response.status_code,
                    headers=headers,
                    media_type=content_type,
                )
        with SessionLocal() as session:
            idempotency_service.remember(
                session, key,
                method=request.method, path=request.url.path,
                status_code=response.status_code, body=body, content_type=content_type,
            )
        headers = {
            name: value for name, value in response.headers.items()
            if name.lower() != "content-length"
        }
        return Response(
            content=body,
            status_code=response.status_code,
            headers=headers,
            media_type=content_type,
        )


@app.middleware("http")
async def no_store_api(request: Request, call_next):
    """API answers are live data: never let the browser reuse them without asking the local server."""
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _automation_token(request: Request) -> str | None:
    token = request.headers.get("x-automation-token")
    if not token:
        authorization = request.headers.get("authorization")
        if authorization and authorization.lower().startswith("bearer "):
            token = authorization[7:].strip()
    return token


@app.middleware("http")
async def api_perimeter(request: Request, call_next):
    """Keep the UI local; allow remote automation only through its API token."""
    client = request.client
    is_local = client is None or client.host in LOCAL_CLIENT_HOSTS
    path = request.url.path
    if not is_local:
        if not path.startswith("/api/"):
            return JSONResponse(
                {"detail": "Веб-интерфейс CRM доступен только на этом компьютере."},
                status_code=403,
            )
        if path.startswith(("/api/system", "/api/maintenance", "/api/integrations")):
            return JSONResponse(
                {"detail": "Этот раздел CRM доступен только локально."}, status_code=403
            )
        if path.startswith("/api/backup") and path not in {"/api/backup.json", "/api/backup.zip"}:
            return JSONResponse(
                {"detail": "Этот раздел CRM доступен только локально."}, status_code=403
            )
        token = _automation_token(request)
        with SessionLocal() as session:
            valid = api_access_service.verify_api_token(session, token)
        if not valid:
            return JSONResponse(
                {"detail": "Нужен API-токен автоматизации."}, status_code=401
            )
        return await call_next(request)
    host_header = request.headers.get("host", "").strip().lower()
    if host_header.startswith("["):
        host_name = host_header[1:].split("]", 1)[0]
    elif ":" in host_header:
        host_name = host_header.rsplit(":", 1)[0]
    else:
        host_name = host_header
    if host_name and host_name not in LOCAL_HOST_NAMES:
        return JSONResponse(
            {"detail": "CRM доступна только по локальному адресу."}, status_code=403
        )
    if path.startswith(UI_TOKEN_REQUIRED_PREFIXES):
        expected = getattr(app.state, "shutdown_token", None)
        if not expected:
            return JSONResponse(
                {"detail": "CRM запущена в режиме разработки: защита API недоступна."},
                status_code=503,
            )
        token = request.headers.get("X-CRM-Token")
        if not token or not secrets.compare_digest(token, expected):
            return JSONResponse(
                {"detail": "Нужен токен страницы CRM."}, status_code=403
            )
    return await call_next(request)


logger = logging.getLogger(__name__)


async def _stale_calculation_cleanup_loop() -> None:
    while True:
        try:
            with SessionLocal() as session:
                result = cleanup_stale_calculations(session)
            if result["deleted_attempts"]:
                logger.info(
                    "Removed %s stale calculation attempts; marked %s requests for recalculation",
                    result["deleted_attempts"],
                    result["marked_for_recalculation"],
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Automatic stale calculation cleanup failed; it will retry in one hour")
        await asyncio.sleep(3600)


@app.get("/api/health")
def health() -> dict[str, str]:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ok", "database": "ok"}


@app.get("/api/system/update")
def update_status(force: bool = Query(default=False)) -> dict[str, object]:
    return check_for_update(force=force)


@app.post("/api/system/shutdown")
def shutdown_endpoint(
    x_crm_token: str | None = Header(default=None, alias="X-CRM-Token"),
) -> dict[str, str]:
    """Ask the running server to stop cleanly (the «Выход» button in the web UI).

    The token is generated at startup and rendered into the page; without it a random web page
    could shut the CRM down from the browser.
    """
    server = getattr(app.state, "server", None)
    token = getattr(app.state, "shutdown_token", None)
    if server is None or not token:
        raise HTTPException(
            status_code=503,
            detail="CRM запущена в режиме разработки: закрытие из интерфейса недоступно.",
        )
    if not x_crm_token or not secrets.compare_digest(x_crm_token, token):
        raise HTTPException(status_code=403, detail="Неверный ключ закрытия.")
    app.state.leaving_at = None
    server.should_exit = True
    return {"status": "closing"}


@app.post("/api/system/heartbeat")
def heartbeat_endpoint(
    x_crm_token: str | None = Header(default=None, alias="X-CRM-Token"),
) -> dict[str, str]:
    """Keepalive from an open CRM tab; clears a pending browser-close shutdown."""
    server = getattr(app.state, "server", None)
    token = getattr(app.state, "shutdown_token", None)
    if server is None or not token:
        raise HTTPException(status_code=503, detail="CRM запущена в режиме разработки.")
    if not x_crm_token or not secrets.compare_digest(x_crm_token, token):
        raise HTTPException(status_code=403, detail="Неверный ключ.")
    app.state.last_heartbeat = time.monotonic()
    app.state.leaving_at = None
    return {"status": "alive"}


@app.post("/api/system/leaving")
def leaving_endpoint(
    x_crm_token: str | None = Header(default=None, alias="X-CRM-Token"),
) -> dict[str, str]:
    """Mark that the page is unloading; a heartbeat from another tab cancels it."""
    server = getattr(app.state, "server", None)
    token = getattr(app.state, "shutdown_token", None)
    if server is None or not token:
        raise HTTPException(status_code=503, detail="CRM запущена в режиме разработки.")
    if not x_crm_token or not secrets.compare_digest(x_crm_token, token):
        raise HTTPException(status_code=403, detail="Неверный ключ.")
    app.state.leaving_at = time.monotonic()
    return {"status": "leaving"}


@app.get("/api/clients", response_model=list[ClientRead])
def clients(
    limit: int = Query(default=100, ge=1, le=500),
    q: str | None = Query(default=None, max_length=100),
    session: Session = Depends(get_session),
) -> list:
    return list_clients(session, limit=limit, q=q)


@app.get("/api/clients/phone-matches", response_model=list[ClientPhoneMatch])
def phone_matches(
    q: str = Query(min_length=4, max_length=11),
    exclude_client_id: UUID | None = None,
    session: Session = Depends(get_session),
) -> list[ClientPhoneMatch]:
    return find_phone_matches(session, q, exclude_client_id=exclude_client_id)


@app.get("/api/clients/search", response_model=list[ClientSearchResult])
def client_search(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[ClientSearchResult]:
    return search_clients(session, q, limit=limit)


@app.get("/api/search", response_model=list[SearchResultRead])
def everything_search(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[SearchResultRead]:
    """Dashboard search: clients, requests and policies in one list."""
    return search_everything(session, q, limit=limit)


@app.get("/api/clients/stats", response_model=list[ClientStatsRead])
def clients_stats(session: Session = Depends(get_session)) -> list[ClientStatsRead]:
    """Active policies, requests in work and open tasks per client — the numbers on the cards."""
    return client_stats(session)


@app.get("/api/clients/{client_id}/addresses", response_model=list[ClientAddressRead])
def client_addresses(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientAddressRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_addresses(session, client_id)


@app.post(
    "/api/clients/{client_id}/addresses",
    response_model=ClientAddressRead,
    status_code=201,
)
def create_client_address_endpoint(
    client_id: UUID, data: ClientAddressCreate, session: Session = Depends(get_session)
) -> ClientAddressRead:
    result = create_client_address(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.put(
    "/api/clients/{client_id}/addresses/{address_id}",
    response_model=ClientAddressRead,
)
def update_client_address_endpoint(
    client_id: UUID, address_id: UUID, data: ClientAddressCreate,
    session: Session = Depends(get_session),
) -> ClientAddressRead:
    result = update_client_address(session, client_id, address_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Address not found")
    return result


@app.delete("/api/clients/{client_id}/addresses/{address_id}")
def delete_client_address_endpoint(
    client_id: UUID, address_id: UUID, session: Session = Depends(get_session)
) -> dict[str, bool]:
    if not delete_client_address(session, client_id, address_id):
        raise HTTPException(status_code=404, detail="Address not found")
    return {"deleted": True}


@app.get("/api/clients/{client_id}/objects", response_model=list[ClientObjectRead])
def client_objects_endpoint(
    client_id: UUID, session: Session = Depends(get_session)
) -> list:
    return list_client_objects(session, client_id)


@app.post(
    "/api/clients/{client_id}/objects", response_model=ClientObjectRead, status_code=201
)
def create_client_object_endpoint(
    client_id: UUID, data: ClientObjectCreate, session: Session = Depends(get_session)
) -> ClientObjectRead:
    result = create_client_object(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.put(
    "/api/clients/{client_id}/objects/{object_id}", response_model=ClientObjectRead
)
def update_client_object_endpoint(
    client_id: UUID, object_id: UUID, data: ClientObjectCreate,
    session: Session = Depends(get_session),
) -> ClientObjectRead:
    result = update_client_object(session, client_id, object_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Object not found")
    return result


@app.delete("/api/clients/{client_id}/objects/{object_id}")
def delete_client_object_endpoint(
    client_id: UUID, object_id: UUID, session: Session = Depends(get_session)
) -> dict[str, bool]:
    if not delete_client_object(session, client_id, object_id):
        raise HTTPException(status_code=404, detail="Object not found")
    return {"deleted": True}


class IntegrationUpdate(BaseModel):
    enabled: bool | None = None
    secret: str | None = Field(default=None, max_length=500)


def _provider_or_404(call, *args, **kwargs) -> dict[str, object]:
    try:
        return call(*args, **kwargs)
    except integrations_service.UnknownProvider as error:
        raise HTTPException(status_code=404, detail="Integration not found") from error


@app.get("/api/integrations")
def integrations_list(session: Session = Depends(get_session)) -> list[dict[str, object]]:
    return integrations_service.list_integrations(session)


@app.put("/api/integrations/{provider}")
def integration_update(
    provider: str, data: IntegrationUpdate, session: Session = Depends(get_session)
) -> dict[str, object]:
    return _provider_or_404(
        integrations_service.update_integration,
        session, provider, enabled=data.enabled, secret=data.secret,
    )


@app.delete("/api/integrations/{provider}/secret")
def integration_clear_secret(
    provider: str, session: Session = Depends(get_session)
) -> dict[str, object]:
    return _provider_or_404(integrations_service.clear_secret, session, provider)


@app.post("/api/integrations/{provider}/check")
def integration_check(provider: str, session: Session = Depends(get_session)) -> dict[str, object]:
    return _provider_or_404(integrations_service.run_check, session, provider)


@app.get("/api/integrations/dadata/status")
def dadata_status(session: Session = Depends(get_session)) -> dict[str, object]:
    creds = integrations_service.resolve_credentials(session, "dadata")
    return {"enabled": creds.enabled, "configured": bool(creds.secret), "available": creds.available}


@app.get("/api/integrations/dadata/address")
def dadata_address_suggestions(
    q: str = Query(min_length=3, max_length=200), session: Session = Depends(get_session)
) -> dict:
    creds = integrations_service.resolve_credentials(session, "dadata")
    try:
        suggestions = suggest_addresses(q, credentials=creds)
    except DaDataUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"suggestions": suggestions, "configured": creds.available}


@app.get("/api/integrations/dadata/fms-unit")
def dadata_fms_suggestions(
    q: str = Query(min_length=3, max_length=100), session: Session = Depends(get_session)
) -> dict:
    creds = integrations_service.resolve_credentials(session, "dadata")
    try:
        suggestions = suggest_fms_units(q, credentials=creds)
    except DaDataUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return {"suggestions": suggestions, "configured": creds.available}


@app.get("/api/integrations/dadata/country")
def dadata_country_suggestions(
    q: str = Query(min_length=2, max_length=100), session: Session = Depends(get_session)
) -> dict:
    """Country names only, in Cyrillic — no codes or extra fields for the ВУ form."""
    creds = integrations_service.resolve_credentials(session, "dadata")
    try:
        suggestions = suggest_countries(q, credentials=creds)
    except DaDataUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    names: list[str] = []
    for item in suggestions:
        value = (item.get("value") or "").strip()
        if value and value not in names:
            names.append(value)
    return {"suggestions": names, "configured": creds.available}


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


@app.delete("/api/clients/{client_id}")
def archive_client_endpoint(
    client_id: UUID, session: Session = Depends(get_session)
) -> dict[str, bool]:
    if not archive_client(session, client_id):
        raise HTTPException(status_code=404, detail="Client not found")
    return {"deleted": True, "archived": True}


@app.get("/api/trash/clients")
def trash_clients_endpoint(session: Session = Depends(get_session)) -> list[dict[str, object]]:
    """Clients hidden by «Удалить карточку», with enough data to recognise them."""
    result = []
    for client in list_archived_clients(session):
        phone = next(
            (contact.value for contact in client.contacts if contact.contact_type == "phone"
             and contact.archived_at is None),
            None,
        )
        name = " ".join(
            part for part in (client.last_name, client.first_name, client.middle_name) if part
        ) or client.organization_name or "Без имени"
        result.append({
            "id": client.id,
            "name": name,
            "phone": phone,
            "archived_at": client.archived_at.isoformat() if client.archived_at else None,
        })
    return result


@app.post("/api/clients/{client_id}/restore")
def restore_client_endpoint(
    client_id: UUID, session: Session = Depends(get_session)
) -> dict[str, bool]:
    if not restore_client(session, client_id):
        raise HTTPException(status_code=404, detail="Client not found in the trash")
    return {"restored": True}


@app.get("/api/trash/items")
def trash_items_endpoint(session: Session = Depends(get_session)) -> list[dict[str, object]]:
    """Deleted tasks and policies kept for a restore."""
    return [
        {
            "id": item.id,
            "entity_type": item.entity_type,
            "entity_label": ENTITY_LABELS.get(item.entity_type, item.entity_type),
            "title": item.title,
            "deleted_at": item.deleted_at.isoformat() if item.deleted_at else None,
        }
        for item in list_deleted(session)
    ]


@app.post("/api/trash/items/{item_id}/restore")
def restore_trash_item_endpoint(
    item_id: UUID, session: Session = Depends(get_session)
) -> dict[str, object]:
    try:
        entity_type = restore_item(session, item_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if entity_type is None:
        raise HTTPException(status_code=404, detail="Trash item not found")
    return {"restored": True, "entity_type": entity_type}


@app.delete("/api/trash/items/{item_id}", status_code=204)
def purge_trash_item_endpoint(
    item_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not purge_item(session, item_id):
        raise HTTPException(status_code=404, detail="Trash item not found")


@app.get("/api/clients/{client_id}/notes", response_model=list[ClientNoteRead])
def client_notes(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientNoteRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_notes(session, client_id)


@app.post("/api/clients/{client_id}/notes", response_model=ClientNoteRead, status_code=201)
def create_client_note_endpoint(
    client_id: UUID, data: ClientNoteCreate, session: Session = Depends(get_session)
) -> ClientNoteRead:
    result = create_client_note(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.put("/api/clients/{client_id}/notes/{note_id}", response_model=ClientNoteRead)
def update_client_note_endpoint(
    client_id: UUID,
    note_id: UUID,
    data: ClientNoteUpdate,
    session: Session = Depends(get_session),
) -> ClientNoteRead:
    result = update_client_note(session, client_id, note_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Note not found")
    return result


@app.delete("/api/clients/{client_id}/notes/{note_id}", status_code=204)
def delete_client_note_endpoint(
    client_id: UUID, note_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_client_note(session, client_id, note_id):
        raise HTTPException(status_code=404, detail="Note not found")


@app.get("/api/message-templates", response_model=list[MessageTemplateRead])
def message_templates_endpoint(session: Session = Depends(get_session)) -> list[MessageTemplateRead]:
    return list_templates(session)


@app.post("/api/message-templates", response_model=MessageTemplateRead, status_code=201)
def create_message_template_endpoint(
    data: MessageTemplateCreate, session: Session = Depends(get_session)
) -> MessageTemplateRead:
    return create_template(session, data)


@app.put("/api/message-templates/{template_id}", response_model=MessageTemplateRead)
def update_message_template_endpoint(
    template_id: UUID, data: MessageTemplateUpdate, session: Session = Depends(get_session)
) -> MessageTemplateRead:
    result = update_template(session, template_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Message template not found")
    return result


@app.delete("/api/message-templates/{template_id}", status_code=204)
def delete_message_template_endpoint(
    template_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_template(session, template_id):
        raise HTTPException(status_code=404, detail="Message template not found")


@app.post("/api/clients/{client_id}/compose-message", response_model=ComposeMessageRead)
def compose_message_endpoint(
    client_id: UUID, data: ComposeMessageRequest, session: Session = Depends(get_session)
) -> ComposeMessageRead:
    result = compose_message(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client, template or linked record not found")
    return result


@app.post("/api/clients/{client_id}/messages", response_model=SentMessageRead, status_code=201)
def log_sent_message_endpoint(
    client_id: UUID, data: SentMessageCreate, session: Session = Depends(get_session)
) -> SentMessageRead:
    result = log_sent_message(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


class OcrStatusRead(BaseModel):
    enabled: bool
    installed: bool
    models: bool
    model_dir: str
    max_side: int


@app.get("/api/ocr/status", response_model=OcrStatusRead)
def ocr_status() -> OcrStatusRead:
    """Whether recognition is switched on and its models are in place."""
    return OcrStatusRead(enabled=settings.ocr_enabled, max_side=ocr_engine.MAX_SIDE, **ocr_engine.availability())


@app.post("/api/ocr/document")
async def ocr_document_endpoint(request: Request) -> dict[str, Any]:
    """Recognise a document scan (raw JPG/PNG/WebP body) and return its fields and text blocks.

    The CPU work runs in a worker thread, so the event loop keeps serving other pages.
    """
    if not settings.ocr_enabled:
        raise HTTPException(status_code=503, detail="Распознавание документов выключено в настройках.")
    data = await _read_limited_body(
        request, ocr_engine.MAX_BYTES, "Файл больше 20 МБ."
    )
    try:
        primary, extra = await asyncio.to_thread(ocr_engine.recognize_document, data)
        result = await asyncio.to_thread(ocr_documents.parse_result, primary, extra)
    except ocr_engine.OcrUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ocr_engine.OcrError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return result


@app.get("/api/clients/{client_id}/documents", response_model=list[ClientDocumentRead])
def client_documents(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientDocumentRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_documents(session, client_id)


@app.post(
    "/api/clients/{client_id}/documents",
    response_model=ClientDocumentRead,
    status_code=201,
)
def create_client_document_endpoint(
    client_id: UUID, data: ClientDocumentCreate, session: Session = Depends(get_session)
) -> ClientDocumentRead:
    try:
        result = create_client_document(session, client_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.put(
    "/api/clients/{client_id}/documents/{document_id}",
    response_model=ClientDocumentRead,
)
def update_client_document_endpoint(
    client_id: UUID,
    document_id: UUID,
    data: ClientDocumentCreate,
    session: Session = Depends(get_session),
) -> ClientDocumentRead:
    try:
        result = update_client_document(session, client_id, document_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return result


@app.post(
    "/api/clients/{client_id}/documents/{document_id}/file",
    response_model=ClientDocumentFileRead,
    status_code=201,
)
async def upload_client_document_file(
    client_id: UUID,
    document_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
) -> ClientDocumentFileRead:
    """Attach a scan (raw body) to a client document; the original name comes in X-File-Name."""
    document = document_files.open_document(session, client_id, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    data = await _read_limited_body(
        request, document_files.MAX_BYTES, "Файл больше 20 МБ."
    )
    try:
        record = document_files.save_file(
            session,
            document,
            data=data,
            file_name=unquote(request.headers.get("x-file-name") or "scan"),
            content_type=request.headers.get("content-type"),
        )
    except document_files.DocumentFileError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return ClientDocumentFileRead.model_validate(record)


@app.get("/api/clients/{client_id}/documents/{document_id}/file")
def download_client_document_file(
    client_id: UUID,
    document_id: UUID,
    session: Session = Depends(get_session),
) -> Response:
    if document_files.open_document(session, client_id, document_id) is None:
        raise HTTPException(status_code=404, detail="Document not found")
    found = document_files.read_file(session, document_id)
    if found is None:
        raise HTTPException(status_code=404, detail="File not found")
    path, record = found
    return FileResponse(
        path,
        media_type=record.content_type,
        headers=document_files.download_headers(record),
    )


@app.delete("/api/clients/{client_id}/documents/{document_id}/file", status_code=204)
def delete_client_document_file(
    client_id: UUID,
    document_id: UUID,
    session: Session = Depends(get_session),
) -> None:
    if document_files.open_document(session, client_id, document_id) is None:
        raise HTTPException(status_code=404, detail="Document not found")
    if not document_files.delete_file(session, document_id):
        raise HTTPException(status_code=404, detail="File not found")


@app.get(
    "/api/clients/{client_id}/driver-licenses",
    response_model=list[DriverLicenseRead],
)
def client_driver_licenses(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[DriverLicenseRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_driver_licenses(session, client_id)


@app.get("/api/driver-licenses/{license_id}", response_model=DriverLicenseRead)
def driver_license_detail(
    license_id: UUID, session: Session = Depends(get_session)
) -> DriverLicenseRead:
    result = get_driver_license(session, license_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Driver license not found")
    return result


@app.post(
    "/api/clients/{client_id}/driver-licenses",
    response_model=DriverLicenseRead,
    status_code=201,
)
def create_client_driver_license(
    client_id: UUID,
    data: DriverLicenseCreate,
    session: Session = Depends(get_session),
) -> DriverLicenseRead:
    result = create_driver_license(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.delete("/api/driver-licenses/{license_id}")
def delete_driver_license_endpoint(
    license_id: UUID, session: Session = Depends(get_session)
) -> dict[str, bool]:
    if not delete_driver_license(session, license_id):
        raise HTTPException(status_code=404, detail="Driver license not found")
    return {"deleted": True}


@app.put("/api/driver-licenses/{license_id}", response_model=DriverLicenseRead)
def update_driver_license_endpoint(
    license_id: UUID,
    data: DriverLicenseCreate,
    session: Session = Depends(get_session),
) -> DriverLicenseRead:
    result = update_driver_license(session, license_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Driver license not found")
    return result


@app.get("/api/clients/{client_id}/relationships", response_model=list[ClientRelationshipRead])
def client_relationships(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientRelationshipRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_relationships(session, client_id)


@app.post("/api/clients/{client_id}/relationships", response_model=ClientRelationshipRead, status_code=201)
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


@app.get("/api/clients/{client_id}/vehicles", response_model=list[VehicleRead])
def client_vehicles(
    client_id: UUID,
    include_related: bool = Query(default=True),
    session: Session = Depends(get_session),
) -> list[VehicleRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_client_vehicles(session, client_id, include_related=include_related)


@app.post("/api/clients/{client_id}/vehicles", response_model=VehicleRead, status_code=201)
def create_client_vehicle_endpoint(
    client_id: UUID,
    data: VehicleCreate,
    session: Session = Depends(get_session),
) -> VehicleRead:
    result = create_client_vehicle(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.get("/api/vehicles/search", response_model=list[VehicleSearchResult])
def vehicle_search(
    q: str = Query(min_length=2, max_length=100),
    limit: int = Query(default=20, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[VehicleSearchResult]:
    return search_vehicles(session, q, limit=limit)


@app.post(
    "/api/clients/{client_id}/vehicles/{vehicle_id}/link",
    response_model=VehicleRead,
)
def link_client_vehicle(
    client_id: UUID,
    vehicle_id: UUID,
    session: Session = Depends(get_session),
) -> VehicleRead:
    result = link_existing_vehicle(session, client_id, vehicle_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Client or vehicle not found")
    return result


@app.delete("/api/clients/{client_id}/vehicles/{vehicle_id}/link", status_code=204)
def unlink_client_vehicle_endpoint(
    client_id: UUID,
    vehicle_id: UUID,
    session: Session = Depends(get_session),
) -> None:
    if not unlink_client_vehicle(session, client_id, vehicle_id):
        raise HTTPException(status_code=404, detail="Vehicle link not found")


@app.put("/api/vehicles/{vehicle_id}", response_model=VehicleRead)
def update_vehicle_endpoint(
    vehicle_id: UUID,
    data: VehicleCreate,
    session: Session = Depends(get_session),
) -> VehicleRead:
    result = update_vehicle(session, vehicle_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Vehicle not found")
    return result


@app.delete("/api/vehicles/{vehicle_id}", status_code=204)
def archive_vehicle_endpoint(
    vehicle_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not archive_vehicle(session, vehicle_id):
        raise HTTPException(status_code=404, detail="Vehicle not found")


@app.get("/api/requests", response_model=list[InsuranceRequestRead])
def requests(
    status: str | None = Query(default=None),
    insurance_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[InsuranceRequestRead]:
    return list_requests(
        session,
        status=status,
        insurance_type=insurance_type,
        limit=limit,
    )


@app.get("/api/requests/board", response_model=RequestBoardRead)
def requests_board(session: Session = Depends(get_session)) -> RequestBoardRead:
    return board_requests(session)


@app.get("/api/clients/{client_id}/requests", response_model=list[InsuranceRequestRead])
def client_requests(
    client_id: UUID,
    status: str | None = Query(default=None),
    insurance_type: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[InsuranceRequestRead]:
    if get_client(session, client_id) is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return list_requests(
        session,
        client_id=client_id,
        status=status,
        insurance_type=insurance_type,
        limit=limit,
    )


IMPORT_DEFAULT_OPTIONS = {
    "match_by": "auto", "duplicate_mode": "skip", "default_due_days": 7,
    "task_type": "general", "allow_without_client": False,
}


def _import_kind(value: str) -> str:
    if value not in import_service.FIELDS:
        raise HTTPException(status_code=400, detail="Неизвестный тип импорта.")
    return value


def _import_options(payload: dict[str, object] | None) -> dict[str, object]:
    options = dict(IMPORT_DEFAULT_OPTIONS)
    for key in options:
        if isinstance(payload, dict) and key in payload:
            options[key] = payload[key]
    return options


def _import_fields(kind: str) -> list[dict[str, object]]:
    return [
        {"key": item.key, "label": item.label, "required": item.required, "kind": item.kind}
        for item in import_service.FIELDS[kind]
    ]


@app.post("/api/imports/preview")
async def import_preview(
    request: Request, kind: str = "clients", delimiter: str = "auto", encoding: str = "auto",
    session: Session = Depends(get_session),
) -> dict[str, object]:
    kind = _import_kind(kind)
    data = await _read_limited_body(
        request, import_service.MAX_BYTES, "Файл больше 10 МБ."
    )
    if not data:
        raise HTTPException(status_code=400, detail="Файл пуст.")
    filename = unquote(request.headers.get("x-file-name") or "import.csv")
    try:
        table = import_service.parse_import_file(filename, data, delimiter, encoding)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if not table.headers:
        raise HTTPException(status_code=400, detail="Не найдена строка заголовков.")
    token = import_service.save_upload(filename, data, kind, delimiter, encoding)
    mapping = import_service.suggest_mapping(table.headers, kind)
    options = _import_options(None)
    preview = import_service.preview_import(session, kind, table, mapping, options)
    return {
        "token": token, "kind": kind, "filename": filename, "headers": table.headers,
        "delimiter": table.delimiter, "encoding": table.encoding, "mapping": mapping,
        "fields": _import_fields(kind), "options": options, "preview": preview,
        "kind_label": import_service.KIND_LABELS[kind],
    }


@app.post("/api/imports/{token}/preview")
def import_repreview(
    token: str, payload: dict[str, object], session: Session = Depends(get_session)
) -> dict[str, object]:
    stored = import_service.load_upload(token)
    if stored is None:
        raise HTTPException(status_code=404, detail="Файл импорта не найден, загрузите его снова.")
    meta, data = stored
    kind = _import_kind(str(payload.get("kind") or meta.get("kind") or "clients"))
    try:
        table = import_service.parse_import_file(
            meta.get("filename", "import.csv"), data,
            str(meta.get("delimiter") or "auto"), str(meta.get("encoding") or "auto"),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    mapping = payload.get("mapping") if isinstance(payload.get("mapping"), dict) else {}
    options = _import_options(payload.get("options") if isinstance(payload.get("options"), dict) else None)
    preview = import_service.preview_import(session, kind, table, mapping, options)
    return {"preview": preview, "mapping": mapping, "options": options}


@app.post("/api/imports/{token}/run")
def import_run(
    token: str, payload: dict[str, object], session: Session = Depends(get_session)
) -> dict[str, object]:
    stored = import_service.load_upload(token)
    if stored is None:
        raise HTTPException(status_code=404, detail="Файл импорта не найден, загрузите его снова.")
    meta, data = stored
    kind = _import_kind(str(payload.get("kind") or meta.get("kind") or "clients"))
    try:
        table = import_service.parse_import_file(
            meta.get("filename", "import.csv"), data,
            str(meta.get("delimiter") or "auto"), str(meta.get("encoding") or "auto"),
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    mapping = payload.get("mapping") if isinstance(payload.get("mapping"), dict) else {}
    options = _import_options(payload.get("options") if isinstance(payload.get("options"), dict) else None)
    result = import_service.run_import(session, kind, table, mapping, options)
    return {"kind": kind, "result": result, "kind_label": import_service.KIND_LABELS[kind]}


@app.get("/api/import-profiles", response_model=list[ImportProfileRead])
def import_profiles(
    kind: str | None = Query(default=None), session: Session = Depends(get_session)
) -> list[ImportProfileRead]:
    if kind is not None:
        kind = _import_kind(kind)
    return list_import_profiles(session, kind)


@app.post("/api/import-profiles", response_model=ImportProfileRead, status_code=201)
def create_import_profile_endpoint(
    data: ImportProfileCreate, session: Session = Depends(get_session)
) -> ImportProfileRead:
    try:
        return create_import_profile(session, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.put("/api/import-profiles/{profile_id}", response_model=ImportProfileRead)
def update_import_profile_endpoint(
    profile_id: UUID, data: ImportProfileUpdate, session: Session = Depends(get_session)
) -> ImportProfileRead:
    try:
        result = update_import_profile(session, profile_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Import profile not found")
    return result


@app.delete("/api/import-profiles/{profile_id}", status_code=204)
def delete_import_profile_endpoint(
    profile_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_import_profile(session, profile_id):
        raise HTTPException(status_code=404, detail="Import profile not found")


@app.get("/api/policies/{policy_id}")
def policy_card(
    policy_id: UUID, session: Session = Depends(get_session)
) -> dict[str, object]:
    result = get_policy_detail(session, policy_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return result


@app.put("/api/policies/{policy_id}", response_model=IssuedPolicyRead)
def update_policy_endpoint(
    policy_id: UUID, data: PolicyEdit, session: Session = Depends(get_session)
) -> IssuedPolicyRead:
    """Correct a policy's data; the linked request status is left as it is."""
    try:
        result = update_policy(session, policy_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return result


@app.post("/api/policies/{policy_id}/delete")
def delete_policy_endpoint(
    policy_id: UUID, payload: MaintenanceConfirm, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Delete a policy with a safety copy; open reminders are cancelled."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Удаление полиса не подтверждено.")
    try:
        result = delete_policy(session, policy_id)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return result


@app.get("/api/refusal-reasons", response_model=list[RefusalReasonRead])
def refusal_reasons(
    active: bool = Query(default=False), session: Session = Depends(get_session)
) -> list[RefusalReasonRead]:
    return list_refusal_reasons(session, active_only=active)


@app.post("/api/refusal-reasons", response_model=RefusalReasonRead, status_code=201)
def create_refusal_reason_endpoint(
    data: RefusalReasonCreate, session: Session = Depends(get_session)
) -> RefusalReasonRead:
    try:
        return create_refusal_reason(session, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.put("/api/refusal-reasons/{reason_id}", response_model=RefusalReasonRead)
def update_refusal_reason_endpoint(
    reason_id: UUID, data: RefusalReasonUpdate, session: Session = Depends(get_session)
) -> RefusalReasonRead:
    try:
        result = update_refusal_reason(session, reason_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Refusal reason not found")
    return result


@app.delete("/api/refusal-reasons/{reason_id}", status_code=204)
def delete_refusal_reason_endpoint(
    reason_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_refusal_reason(session, reason_id):
        raise HTTPException(status_code=404, detail="Refusal reason not found")


@app.post("/api/requests/{request_id}/refusal", response_model=InsuranceRequestRead)
def set_request_refusal_endpoint(
    request_id: UUID, data: RequestRefusalUpdate, session: Session = Depends(get_session)
) -> InsuranceRequestRead:
    try:
        result = set_request_refusal(session, request_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post("/api/policies/{policy_id}/renew")
def policy_renew(
    policy_id: UUID, session: Session = Depends(get_session)
) -> dict[str, object]:
    request_id = renew_policy(session, policy_id)
    if request_id is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return {"request_id": request_id}


@app.get("/api/clients/{client_id}/policies", response_model=list[ClientPolicyRead])
def client_policies(
    client_id: UUID, session: Session = Depends(get_session)
) -> list[ClientPolicyRead]:
    """Every policy of the client, newest expiry first — the «Полисы клиента» block."""
    result = list_client_policies(session, client_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.post(
    "/api/clients/{client_id}/policies",
    response_model=IssuedPolicyRead,
    status_code=201,
)
def create_client_policy_endpoint(
    client_id: UUID, data: ExternalPolicyCreate, session: Session = Depends(get_session)
) -> IssuedPolicyRead:
    """A policy the client brought from another agent: no request, renewals still track it."""
    try:
        result = create_client_policy(session, client_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.get("/api/clients/{client_id}/history", response_model=list[ClientHistoryEntryRead])
def client_history(
    client_id: UUID,
    limit: int = Query(default=10, ge=1, le=50),
    session: Session = Depends(get_session),
) -> list[ClientHistoryEntryRead]:
    """Recent status changes across the client's requests — the «История» block."""
    result = list_client_history(session, client_id, limit=limit)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.post(
    "/api/clients/{client_id}/requests",
    response_model=InsuranceRequestRead,
    status_code=201,
)
def create_client_request(
    client_id: UUID,
    data: InsuranceRequestCreate,
    session: Session = Depends(get_session),
) -> InsuranceRequestRead:
    result = create_request(session, client_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.get("/api/requests/{request_id}", response_model=InsuranceRequestRead)
def request_detail(
    request_id: UUID, session: Session = Depends(get_session)
) -> InsuranceRequestRead:
    result = get_request(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.delete("/api/requests/{request_id}", status_code=204)
def delete_request_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> None:
    try:
        deleted = delete_request(session, request_id)
    except (ValueError, MaintenanceError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if not deleted:
        raise HTTPException(status_code=404, detail="Request not found")


@app.put("/api/requests/{request_id}", response_model=InsuranceRequestRead)
def update_request_endpoint(
    request_id: UUID,
    data: InsuranceRequestUpdate,
    session: Session = Depends(get_session),
) -> InsuranceRequestRead:
    try:
        result = update_request(session, request_id, data)
    except RequestStatusError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post(
    "/api/clients/{client_id}/requests/full",
    response_model=InsuranceRequestRead,
    status_code=201,
)
def create_request_full_endpoint(
    client_id: UUID,
    data: RequestFullSave,
    session: Session = Depends(get_session),
) -> InsuranceRequestRead:
    try:
        result = save_request_full(session, client_id=client_id, data=data)
    except RequestStatusError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return result


@app.put("/api/requests/{request_id}/full", response_model=InsuranceRequestRead)
def update_request_full_endpoint(
    request_id: UUID,
    data: RequestFullSave,
    session: Session = Depends(get_session),
) -> InsuranceRequestRead:
    try:
        result = save_request_full(session, request_id=request_id, data=data)
    except RequestStatusError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.get(
    "/api/requests/{request_id}/status-history", response_model=list[RequestStatusHistoryRead]
)
def request_status_history_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[RequestStatusHistoryRead]:
    if get_request(session, request_id) is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return [RequestStatusHistoryRead.model_validate(item) for item in list_status_history(session, request_id)]


@app.post(
    "/api/requests/{request_id}/participants",
    response_model=RequestParticipantRead,
    status_code=201,
)
def create_request_participant(
    request_id: UUID,
    data: RequestParticipantCreate,
    session: Session = Depends(get_session),
) -> RequestParticipantRead:
    result = add_request_participant(session, request_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Request or client not found")
    return result


@app.delete("/api/requests/{request_id}/participants/{participant_id}", status_code=204)
def delete_request_participant(
    request_id: UUID,
    participant_id: UUID,
    session: Session = Depends(get_session),
) -> None:
    if not remove_request_participant(session, request_id, participant_id):
        raise HTTPException(status_code=404, detail="Participant not found")


@app.post(
    "/api/requests/{request_id}/objects",
    response_model=RequestObjectRead,
    status_code=201,
)
def create_request_object(
    request_id: UUID,
    data: RequestObjectCreate,
    session: Session = Depends(get_session),
) -> RequestObjectRead:
    try:
        result = add_request_object(session, request_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request or vehicle not found")
    return result


@app.delete("/api/requests/{request_id}/objects/{insured_object_id}", status_code=204)
def delete_request_object(
    request_id: UUID,
    insured_object_id: UUID,
    session: Session = Depends(get_session),
) -> None:
    if not remove_request_object(session, request_id, insured_object_id):
        raise HTTPException(status_code=404, detail="Request object not found")


@app.get("/api/vehicle-catalog")
def vehicle_catalog() -> list[dict]:
    try:
        return get_vehicle_catalog()
    except VehicleCatalogUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@app.get("/api/tasks", response_model=list[TaskRead])
def tasks(
    status: str | None = Query(default=None),
    client_id: UUID | None = Query(default=None),
    request_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[TaskRead]:
    statuses = ["open", "in_progress"] if status == "active" else None
    return list_tasks(
        session,
        status=None if statuses else status,
        statuses=statuses,
        client_id=client_id,
        request_id=request_id,
        limit=limit,
    )


@app.get("/api/tasks/{task_id}", response_model=TaskRead)
def task(task_id: UUID, session: Session = Depends(get_session)) -> TaskRead:
    result = get_task(session, task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.post("/api/tasks", response_model=TaskRead, status_code=201)
def create_task_endpoint(
    data: TaskCreate, session: Session = Depends(get_session)
) -> TaskRead:
    try:
        return create_task(session, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.put("/api/tasks/{task_id}", response_model=TaskRead)
def update_task_endpoint(
    task_id: UUID, data: TaskUpdate, session: Session = Depends(get_session)
) -> TaskRead:
    try:
        result = update_task(session, task_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.delete("/api/tasks/{task_id}", status_code=204)
def delete_task_endpoint(
    task_id: UUID, session: Session = Depends(get_session)
) -> None:
    if not delete_task(session, task_id):
        raise HTTPException(status_code=404, detail="Task not found")


@app.patch("/api/tasks/{task_id}/schedule", response_model=TaskRead)
def reschedule_task_endpoint(
    task_id: UUID, data: TaskScheduleUpdate, session: Session = Depends(get_session)
) -> TaskRead:
    """Move or stretch a task on the Gantt without touching its title, client or status."""
    try:
        result = reschedule_task(session, task_id, data.start_date, data.due_date)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.get("/api/tasks/{task_id}/dependencies", response_model=TaskDependenciesRead)
def task_dependencies_endpoint(
    task_id: UUID, session: Session = Depends(get_session)
) -> TaskDependenciesRead:
    result = list_dependencies(session, task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.put("/api/tasks/{task_id}/dependencies", response_model=TaskDependenciesRead)
def set_task_dependencies_endpoint(
    task_id: UUID, data: TaskDependenciesUpdate, session: Session = Depends(get_session)
) -> TaskDependenciesRead:
    try:
        result = set_dependencies(session, task_id, data.depends_on_ids)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.post("/api/tasks/{task_id}/start", response_model=TaskRead)
def start_task_endpoint(task_id: UUID, session: Session = Depends(get_session)) -> TaskRead:
    """«Взять в работу»: the task is accepted and stays in the active list."""
    try:
        result = start_task(session, task_id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.post("/api/tasks/{task_id}/dismiss", response_model=TaskRead)
def dismiss_task_endpoint(task_id: UUID, session: Session = Depends(get_session)) -> TaskRead:
    """Stop reminding about this task without deleting its history."""
    result = dismiss_task(session, task_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return result


@app.post("/api/tasks/{task_id}/complete", response_model=TaskCompleteResult)
def complete_task_endpoint(
    task_id: UUID,
    create_next: bool = False,
    next_mode: str = "original",
    session: Session = Depends(get_session),
) -> TaskCompleteResult:
    task, next_task, requires_confirmation, message = complete_task(
        session, task_id, create_next=create_next, next_mode=next_mode
    )
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return TaskCompleteResult(
        task=task,
        next_task=next_task,
        requires_confirmation=requires_confirmation,
        message=message,
    )


@app.get(
    "/api/requests/{request_id}/documents",
    response_model=list[RequestDocumentOptionRead],
)
def request_document_options_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[RequestDocumentOptionRead]:
    result = list_request_document_options(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.put(
    "/api/requests/{request_id}/documents",
    response_model=list[RequestDocumentOptionRead],
)
def update_request_document_selections_endpoint(
    request_id: UUID,
    data: RequestDocumentSelectionUpdate,
    session: Session = Depends(get_session),
) -> list[RequestDocumentOptionRead]:
    try:
        result = replace_request_document_selections(
            session, request_id, data.selected_document_ids
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.get(
    "/api/requests/{request_id}/calculations",
    response_model=list[CalculationAttemptRead],
)
def calculation_attempts_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[CalculationAttemptRead]:
    result = list_calculation_attempts(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post(
    "/api/requests/{request_id}/calculations",
    response_model=CalculationAttemptRead,
    status_code=201,
)
def create_calculation_attempt_endpoint(
    request_id: UUID,
    data: CalculationAttemptCreate,
    session: Session = Depends(get_session),
) -> CalculationAttemptRead:
    try:
        result = create_calculation_attempt(session, request_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


class CalculationRunRequest(BaseModel):
    provider_code: str = Field(min_length=1, max_length=100)


@app.get("/api/connectors")
def connectors_list(session: Session = Depends(get_session)) -> list[dict[str, object]]:
    result = []
    for code, connector in CONNECTORS.items():
        creds = integrations_service.resolve_credentials(session, code)
        result.append(
            {
                "code": code,
                "title": connector.info.title,
                "provider_type": connector.info.provider_type,
                "available": creds.available,
            }
        )
    return result


@app.post("/api/requests/{request_id}/calculations/run")
def run_calculation_endpoint(
    request_id: UUID, data: CalculationRunRequest, session: Session = Depends(get_session)
) -> dict[str, object]:
    try:
        result = run_connector_calculation(session, request_id, data.provider_code.strip().lower())
    except ConnectorNotFound as error:
        raise HTTPException(status_code=404, detail="Connector not found") from error
    except (ConnectorUnavailable, ValueError) as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return {
        "attempt": CalculationAttemptRead.model_validate(result["attempt"]).model_dump(mode="json"),
        "quotes": [InsuranceQuoteRead.model_validate(q).model_dump(mode="json") for q in result["quotes"]],
        "reused": result["reused"],
    }


@app.get("/api/requests/{request_id}/quotes", response_model=list[InsuranceQuoteRead])
def request_quotes_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[InsuranceQuoteRead]:
    result = list_request_quotes(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post(
    "/api/requests/{request_id}/calculations/{attempt_id}/quotes",
    response_model=InsuranceQuoteRead,
    status_code=201,
)
def create_quote_endpoint(
    request_id: UUID,
    attempt_id: UUID,
    data: InsuranceQuoteCreate,
    session: Session = Depends(get_session),
) -> InsuranceQuoteRead:
    result = create_quote(session, request_id, attempt_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Calculation attempt not found")
    return result


@app.patch(
    "/api/requests/{request_id}/quotes/{quote_id}", response_model=InsuranceQuoteRead
)
def update_quote_status_endpoint(
    request_id: UUID,
    quote_id: UUID,
    data: InsuranceQuoteStatusUpdate,
    session: Session = Depends(get_session),
) -> InsuranceQuoteRead:
    result = update_quote_status(session, request_id, quote_id, data)
    if result is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    return result


@app.post(
    "/api/requests/{request_id}/quotes/{quote_id}/sent", response_model=InsuranceQuoteRead
)
def mark_quote_sent_endpoint(
    request_id: UUID,
    quote_id: UUID,
    data: InsuranceQuoteSentUpdate,
    session: Session = Depends(get_session),
) -> InsuranceQuoteRead:
    try:
        result = mark_quote_sent(session, request_id, quote_id, data.sent)
    except QuoteStateError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Quote not found")
    return result


@app.get("/api/requests/{request_id}/snapshots", response_model=list[RequestDataSnapshotRead])
def request_snapshots_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[RequestDataSnapshotRead]:
    result = list_request_snapshots(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post(
    "/api/requests/{request_id}/snapshots",
    response_model=RequestDataSnapshotRead,
    status_code=201,
)
def create_request_snapshot_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> RequestDataSnapshotRead:
    result = create_request_snapshot(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result

@app.get("/api/requests/{request_id}/policies", response_model=list[IssuedPolicyRead])
def request_policies_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> list[IssuedPolicyRead]:
    result = list_request_policies(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.post(
    "/api/requests/{request_id}/policies", response_model=IssuedPolicyRead, status_code=201
)
def create_issued_policy_endpoint(
    request_id: UUID, data: IssuedPolicyCreate, session: Session = Depends(get_session)
) -> IssuedPolicyRead:
    try:
        result = create_issued_policy(session, request_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return result


@app.put("/api/requests/{request_id}/policies/{policy_id}", response_model=IssuedPolicyRead)
def update_issued_policy_endpoint(
    request_id: UUID,
    policy_id: UUID,
    data: IssuedPolicyUpdate,
    session: Session = Depends(get_session),
) -> IssuedPolicyRead:
    try:
        result = update_issued_policy(session, request_id, policy_id, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    if result is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return result


@app.get("/api/requests/{request_id}/offers.csv")
def request_offers_csv_endpoint(request_id: UUID, session: Session = Depends(get_session)) -> Response:
    content = get_request_offers_csv(session, request_id)
    if content is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="offers.csv"'},
    )


@app.get("/api/export/portfolio.zip")
def portfolio_export_endpoint(session: Session = Depends(get_session)) -> Response:
    """The whole portfolio: clients, policies and requests as CSV files inside one archive."""
    return Response(
        content=build_portfolio_zip(session),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="portfolio.zip"'},
    )


@app.get("/api/export/clients.csv")
def clients_export_csv_endpoint(session: Session = Depends(get_session)) -> Response:
    """All clients as an Excel-friendly CSV that can also be imported back into this CRM."""
    rows = collect_client_rows(session)
    return Response(
        content=build_clients_csv(rows).encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{export_file_name("csv")}"'
        },
    )


@app.get("/api/export/clients.xlsx")
def clients_export_xlsx_endpoint(session: Session = Depends(get_session)) -> Response:
    """The same client list as a real .xlsx workbook, built without third-party libraries."""
    rows = collect_client_rows(session)
    return Response(
        content=build_clients_xlsx(rows),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{export_file_name("xlsx")}"'
        },
    )


@app.get("/api/backup.json")
def backup_endpoint(session: Session = Depends(get_session)) -> Response:
    """Every table as one JSON file — a copy the owner can keep outside the app."""
    return Response(
        content=backup_bytes(session),
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{backup_file_name()}"'},
    )


@app.get("/api/backup.zip")
def backup_archive_endpoint(
    scans: bool = True, session: Session = Depends(get_session)
) -> Response:
    """One ZIP archive: the database JSON plus the document scans (scans=0 leaves them out)."""
    return Response(
        content=build_archive(session, with_scans=scans),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{archive_file_name(with_scans=scans)}"'
        },
    )


class BackupArchivePayload(BaseModel):
    archive: str


class RestoreArchivePayload(BackupArchivePayload):
    confirm: bool = False


@app.post("/api/backup/archive/preview")
def backup_archive_preview_endpoint(
    payload: BackupArchivePayload, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Show what a ZIP archive contains and what a restore would replace. Changes nothing."""
    return archive_preview(session, _decode_archive(payload.archive))


@app.post("/api/backup/archive/restore")
def backup_archive_restore_endpoint(
    payload: RestoreArchivePayload, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Replace all CRM data and scans with the archive; a safety copy is written first."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Восстановление не подтверждено.")
    data = _decode_archive(payload.archive)
    try:
        return restore_archive(session, data, safety_dir=DEFAULT_SAFETY_DIR)
    except BackupError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


def _decode_archive(value: str) -> bytes:
    try:
        return base64.b64decode(value, validate=True)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="Файл не читается как архив.") from None


class BackupPayload(BaseModel):
    backup: dict[str, Any]


class RestorePayload(BackupPayload):
    confirm: bool = False


@app.post("/api/backup/preview")
def backup_preview_endpoint(
    payload: BackupPayload, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Show what a backup file contains and what a restore would replace. Changes nothing."""
    return preview_backup(session, payload.backup)


@app.post("/api/backup/restore")
def backup_restore_endpoint(
    payload: RestorePayload, session: Session = Depends(get_session)
) -> dict[str, Any]:
    """Replace all CRM data with the backup; a safety copy is written first."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Восстановление не подтверждено.")
    try:
        return restore_backup(session, payload.backup, safety_dir=DEFAULT_SAFETY_DIR)
    except BackupError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.post("/api/maintenance/tasks/delete")
def maintenance_delete_tasks(
    payload: MaintenanceConfirm, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Delete every task, after an automatic safety copy."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Удаление задач не подтверждено.")
    try:
        return delete_all_tasks(session)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/maintenance/requests/delete")
def maintenance_delete_requests(
    payload: MaintenanceConfirm, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Delete every request, after an automatic safety copy. Policies and tasks are kept."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Удаление задач не подтверждено.")
    try:
        return delete_all_requests(session)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/maintenance/documents/delete")
def maintenance_delete_documents(
    payload: MaintenanceConfirm, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Delete every client document and its scan file, after an automatic safety copy."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Удаление документов не подтверждено.")
    try:
        return delete_all_documents(session)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/maintenance/clients/delete")
def maintenance_delete_clients(
    payload: ClientsDeleteRequest, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Hard-delete selected clients (or all when the list is absent) with their data."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Удаление клиентов не подтверждено.")
    try:
        return delete_clients(session, payload.client_ids)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/maintenance/reset")
def maintenance_reset(
    payload: ResetEverythingRequest, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Wipe every business record; settings, templates and import profiles stay."""
    if payload.confirm.strip().upper() != CONFIRM_PHRASE:
        raise HTTPException(
            status_code=400,
            detail=f"Для полного сброса введите слово {CONFIRM_PHRASE}.",
        )
    try:
        return reset_all(session)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.get("/api/maintenance/storage")
def maintenance_storage(session: Session = Depends(get_session)) -> dict[str, object]:
    """Database and folder sizes for the «Данные» page."""
    return storage_overview(session)


@app.post("/api/maintenance/cleanup")
def maintenance_cleanup(
    payload: MaintenanceConfirm, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Remove safe garbage after a safety copy: stale attempts, old keys, temp imports, old trash rows."""
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Очистка не подтверждена.")
    try:
        return cleanup_garbage(session)
    except MaintenanceError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error


@app.post("/api/automation/renewal-backfill")
def renewal_backfill_endpoint(session: Session = Depends(get_session)) -> dict[str, int]:
    """Create missing renewal tasks for policies recorded before automation existed."""
    if not integrations_service.resolve_credentials(session, "auto_renewal_task").available:
        raise HTTPException(status_code=409, detail="Автоматические задачи на продление выключены.")
    created = automation_service.backfill_renewal_tasks(session)
    session.commit()
    return {"created": created}


@app.get("/api/requests/{request_id}/client-message")
def request_client_message_endpoint(
    request_id: UUID, session: Session = Depends(get_session)
) -> dict[str, object]:
    result = get_request_client_message(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    if not result["offers"]:
        raise HTTPException(status_code=409, detail="Нет актуальных предложений для сообщения.")
    return result


@app.post("/api/integrations/{provider}/token")
def integration_generate_token(
    provider: str, session: Session = Depends(get_session)
) -> dict[str, object]:
    """Create a new API token for providers that use one. The token is returned only here."""
    try:
        generated = integrations_service.is_generated(provider)
    except integrations_service.UnknownProvider as error:
        raise HTTPException(status_code=404, detail="Integration not found") from error
    if not generated or provider != api_access_service.PROVIDER:
        raise HTTPException(status_code=400, detail="Этот источник не использует код сопряжения.")
    return {"token": api_access_service.generate_api_token(session)}


def require_automation_token(
    authorization: str | None = Header(default=None),
    x_automation_token: str | None = Header(default=None),
    session: Session = Depends(get_session),
) -> None:
    token = x_automation_token
    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    if not api_access_service.verify_api_token(session, token):
        raise HTTPException(status_code=401, detail="Нужен API-токен автоматизации.")


@app.get("/api/automation/ping", dependencies=[Depends(require_automation_token)])
def automation_ping() -> dict[str, object]:
    return {"ok": True, "api": 1}


@app.get("/api/automation/events", dependencies=[Depends(require_automation_token)])
def automation_events(
    since: str | None = Query(default=None),
    kind: str | None = Query(default=None),
    client_id: UUID | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[dict[str, object]]:
    parsed_since = None
    if since:
        try:
            parsed_since = datetime.fromisoformat(since)
        except ValueError as error:
            raise HTTPException(
                status_code=400, detail="Дата since должна быть в формате ISO 8601."
            ) from error
        if parsed_since.tzinfo is None:
            parsed_since = parsed_since.replace(tzinfo=UTC)
    events = list_events(
        session, since=parsed_since, kind=kind, client_id=client_id, limit=limit
    )
    return [serialize_event(event) for event in events]


@app.get("/api/automation/daily", dependencies=[Depends(require_automation_token)])
def automation_daily(session: Session = Depends(get_session)) -> dict[str, object]:
    """«Сводка дня» for n8n: tasks, renewals and stalled requests in one JSON."""
    return build_daily_summary(session).as_payload()


@app.get("/api/reminders")
def reminders_endpoint(session: Session = Depends(get_session)) -> dict[str, object]:
    """Overdue tasks and renewals within 14 days for the browser notifications."""
    payload = build_daily_summary(session).as_payload()
    renewals = [row for row in payload["renewals"] if row["bucket"] == 14]
    return {
        "today": payload["today"],
        "counts": {"overdue": len(payload["overdue"]), "renewals": len(renewals)},
        "overdue": payload["overdue"],
        "renewals": renewals,
    }


@app.get("/api/automation/renewals", dependencies=[Depends(require_automation_token)])
def automation_renewals(
    window: int = Query(default=60, ge=1, le=365),
    session: Session = Depends(get_session),
) -> dict[str, object]:
    """«Контроль продлений»: policies due within `window` days and their renewal-task state."""
    try:
        return automation_feeds_service.renewal_feed(session, window_days=window)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@app.get("/api/automation/tasks/overdue", dependencies=[Depends(require_automation_token)])
def automation_overdue_tasks(
    days: int = Query(default=2, ge=1, le=365),
    limit: int = Query(default=200, ge=1, le=500),
    session: Session = Depends(get_session),
) -> dict[str, object]:
    """«Эскалация просрочек»: active tasks overdue by at least `days`."""
    try:
        return automation_feeds_service.overdue_tasks_feed(session, days=days, limit=limit)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
