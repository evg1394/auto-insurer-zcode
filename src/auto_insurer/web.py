from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .db import SessionLocal
from .services.clients import list_clients
from .services.tasks import list_tasks

WEB_DIR = Path(__file__).parent / "web"
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
router = APIRouter()


def render_with_task_ui(request: Request, template_name: str, context: dict) -> HTMLResponse:
    response = templates.TemplateResponse(request=request, name=template_name, context=context)
    body = response.body.decode("utf-8")
    body = body.replace("</body>", '<script src="/static/task-ui.js"></script></body>')
    headers = {key: value for key, value in response.headers.items() if key.lower() != "content-length"}
    return HTMLResponse(content=body, status_code=response.status_code, headers=headers)


@router.get("/", name="web_home")
def home(request: Request):
    with SessionLocal() as session:
        tasks = list_tasks(session, status="open", limit=100)
        clients = list_clients(session, limit=500)
    return render_with_task_ui(request, "index.html", {"tasks": tasks, "clients": clients})


@router.get("/clients", name="web_clients")
def clients_page(request: Request):
    with SessionLocal() as session:
        clients = list_clients(session)
    return render_with_task_ui(request, "clients.html", {"clients": clients})


@router.get("/pipeline", name="web_pipeline")
def pipeline_page(request: Request):
    return render_with_task_ui(request, "pipeline.html", {})
