from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from .db import SessionLocal
from .services.clients import list_clients
from .services.tasks import list_tasks

WEB_DIR = Path(__file__).parent / "web"
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
router = APIRouter()


@router.get("/", name="web_home")
def home(request: Request):
    with SessionLocal() as session:
        tasks = list_tasks(session, status="open", limit=100)
        clients = list_clients(session, limit=500)
    return templates.TemplateResponse(request=request, name="index.html", context={"tasks": tasks, "clients": clients})


@router.get("/clients", name="web_clients")
def clients_page(request: Request):
    with SessionLocal() as session:
        clients = list_clients(session)
    return templates.TemplateResponse(request=request, name="clients.html", context={"clients": clients})
