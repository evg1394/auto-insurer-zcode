import logging
from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from .db import SessionLocal
from .services.analytics import analytics_overview
from .services.clients import list_clients
from .services.dashboard import get_sales_overview
from .services.tasks import list_tasks

WEB_DIR = Path(__file__).parent / "web"
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
router = APIRouter()


def shutdown_token(request: Request) -> str:
    """Secret rendered into pages so that only this UI can stop the server."""
    return getattr(request.app.state, "shutdown_token", "")


def render_with_task_ui(request: Request, template_name: str, context: dict) -> HTMLResponse:
    context.setdefault("shutdown_token", shutdown_token(request))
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
        try:
            sales = get_sales_overview(session)
        except Exception:  # the dashboard must open even if the optional indicators fail
            logging.getLogger(__name__).exception("Sales overview could not be built")
            session.rollback()
            sales = None
    return render_with_task_ui(
        request, "index.html", {"tasks": tasks, "clients": clients, "sales": sales}
    )


@router.get("/clients", name="web_clients")
def clients_page(request: Request):
    with SessionLocal() as session:
        clients = list_clients(session)
    return render_with_task_ui(request, "clients.html", {"clients": clients})


@router.get("/pipeline", name="web_pipeline")
def pipeline_page(request: Request):
    return render_with_task_ui(request, "pipeline.html", {})


@router.get("/analytics", name="web_analytics")
def analytics_page(request: Request):
    with SessionLocal() as session:
        data = analytics_overview(session)
    return templates.TemplateResponse(
        request=request,
        name="analytics.html",
        context={"data": data, "shutdown_token": shutdown_token(request)},
    )


@router.get("/settings/integrations", name="web_integrations")
def integrations_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="integrations.html", context={"shutdown_token": shutdown_token(request)}
    )


@router.get("/settings/data", name="web_data")
def data_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="data.html", context={"shutdown_token": shutdown_token(request)}
    )
