from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.templating import Jinja2Templates

from .db import SessionLocal
from .services.clients import list_clients

WEB_DIR = Path(__file__).parent / "web"
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
router = APIRouter()


@router.get("/", name="web_home")
def home(request: Request):
    with SessionLocal() as session:
        clients = list_clients(session)
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"clients": clients},
    )
