import logging
from datetime import date
from pathlib import Path
from urllib.parse import urlencode
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from .db import SessionLocal
from .services.analytics import analytics_overview, period_bounds
from .services.calculations import list_request_quotes
from .services.client_360 import TIMELINE_FILTERS, TIMELINE_GROUPS, client_overview
from .services.clients import list_clients
from .services.daily_summary import build_daily_summary
from .services.dashboard import get_sales_overview
from .services.deals import deals_summary
from .services.document_directory import DocumentFilter, document_directory
from .services.message_templates import VARIABLES, list_templates
from .services.offers_export import STATUS_LABELS as QUOTE_STATUS_LABELS
from .services.policy_directory import (
    EXPIRY_OPTIONS,
    PAYMENT_STATUS_LABELS,
    POLICY_STATUS_LABELS,
    PolicyFilter,
    policy_directory,
)
from .services.refusal_reasons import list_refusal_reasons
from .services.renewals import get_policy_detail, renewals_overview
from .services.request_statuses import STATUS_LABELS, STATUS_TONES
from .services.requests import INSURANCE_TYPE_LABELS, get_request
from .services.task_calendar import TASK_TYPE_LABELS, WEEKDAYS, calendar_overview
from .services.task_directory import (
    GANTT_SCALES,
    GANTT_STATUS_OPTIONS,
    PERIOD_OPTIONS,
    STATUS_OPTIONS,
    TYPE_OPTIONS,
    TaskFilter,
    task_board,
    task_directory,
    task_gantt,
)
from .services.tasks import list_tasks
from .version import __version__

WEB_DIR = Path(__file__).parent / "web"
templates = Jinja2Templates(directory=str(WEB_DIR / "templates"))
templates.env.globals["app_version"] = __version__
router = APIRouter()


def shutdown_token(request: Request) -> str:
    """Secret rendered into pages so that only this UI can stop the server."""
    return getattr(request.app.state, "shutdown_token", "")


def render_page(request: Request, template_name: str, context: dict):
    context.setdefault("shutdown_token", shutdown_token(request))
    return templates.TemplateResponse(request=request, name=template_name, context=context)


@router.get("/", name="web_home")
def home(request: Request):
    with SessionLocal() as session:
        tasks = list_tasks(session, statuses=["open", "in_progress"], limit=100)
        clients = list_clients(session, limit=500)
        try:
            sales = get_sales_overview(session)
        except Exception:  # the dashboard must open even if the optional indicators fail
            logging.getLogger(__name__).exception("Sales overview could not be built")
            session.rollback()
            sales = None
    return render_page(
        request, "index.html", {"tasks": tasks, "clients": clients, "sales": sales}
    )


@router.get("/clients", name="web_clients")
def clients_page(request: Request):
    params = request.query_params
    open_id = params.get("open")
    full_edit = params.get("edit") == "1" or params.get("request")
    if open_id and not full_edit:
        try:
            UUID(open_id)
        except ValueError:
            pass
        else:
            return RedirectResponse(f"/clients/{open_id}", status_code=302)
    with SessionLocal() as session:
        clients = list_clients(session, limit=None)
    return render_page(request, "clients.html", {"clients": clients})






@router.get("/renewals", name="web_renewals")
def renewals_page(request: Request):
    with SessionLocal() as session:
        overview = renewals_overview(session)
    return templates.TemplateResponse(
        request=request,
        name="renewals.html",
        context={"overview": overview, "shutdown_token": shutdown_token(request)},
    )

@router.get("/requests/{request_id}", name="web_request_page")
def request_page(request: Request, request_id: UUID):
    with SessionLocal() as session:
        result = get_request(session, request_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    return templates.TemplateResponse(
        request=request,
        name="request_page.html",
        context={
            "request_id": request_id,
            "request_title": result.title,
            "request_status": STATUS_LABELS.get(result.status, result.status),
            "shutdown_token": shutdown_token(request),
        },
    )

@router.get("/print/requests/{request_id}", name="web_print_request")
def print_request_page(request: Request, request_id: UUID):
    with SessionLocal() as session:
        result = get_request(session, request_id)
        quotes = list_request_quotes(session, request_id) if result else None
    if result is None:
        raise HTTPException(status_code=404, detail="Request not found")
    offers = [
        {
            "insurer_name": quote.insurer_name,
            "product_name": quote.product_name,
            "premium_text": f"{quote.premium_amount:,.2f}".replace(",", " ").replace(".", ","),
            "currency": quote.currency,
            "status_label": QUOTE_STATUS_LABELS.get(quote.status, quote.status),
        }
        for quote in (quotes or [])
    ]
    return templates.TemplateResponse(
        request=request,
        name="print_request.html",
        context={
            "card": result,
            "offers": offers,
            "insurance_type_label": INSURANCE_TYPE_LABELS.get(
                result.insurance_type, result.insurance_type
            ),
            "status_label": STATUS_LABELS.get(result.status, result.status),
            "generated": date.today(),
        },
    )


@router.get("/print/policies/{policy_id}", name="web_print_policy")
def print_policy_page(request: Request, policy_id: UUID):
    with SessionLocal() as session:
        policy = get_policy_detail(session, policy_id)
    if policy is None:
        raise HTTPException(status_code=404, detail="Policy not found")
    return templates.TemplateResponse(
        request=request,
        name="print_policy.html",
        context={"policy": policy, "generated": date.today()},
    )


@router.get("/clients/{client_id}", name="web_client_360")
def client_360_page(request: Request, client_id: UUID):
    with SessionLocal() as session:
        overview = client_overview(session, client_id)
    if overview is None:
        raise HTTPException(status_code=404, detail="Client not found")
    return templates.TemplateResponse(
        request=request,
        name="client_360.html",
        context={
            "overview": overview,
            "request_labels": STATUS_LABELS,
            "request_tones": STATUS_TONES,
            "timeline_filters": TIMELINE_FILTERS,
            "timeline_groups": TIMELINE_GROUPS,
            "shutdown_token": shutdown_token(request),
        },
    )


@router.get("/summary", name="web_summary")
def summary_page(request: Request):
    with SessionLocal() as session:
        summary = build_daily_summary(session)
    return templates.TemplateResponse(
        request=request,
        name="summary.html",
        context={"summary": summary, "shutdown_token": shutdown_token(request)},
    )


@router.get("/pipeline", name="web_pipeline")
def pipeline_page(request: Request):
    return render_page(request, "pipeline.html", {})


@router.get("/help", name="web_help")
def help_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="help.html",
        context={"shutdown_token": shutdown_token(request)},
    )


@router.get("/about", name="web_about")
def about_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="about.html",
        context={"shutdown_token": shutdown_token(request)},
    )


@router.get("/analytics", name="web_analytics")
def analytics_page(request: Request, start: str | None = None, end: str | None = None):
    try:
        period_end = date.fromisoformat(end) if end else date.today()
        period_start = date.fromisoformat(start) if start else None
    except ValueError as error:
        raise HTTPException(
            status_code=400, detail="Даты периода должны быть в формате ГГГГ-ММ-ДД."
        ) from error
    if period_start and period_start > period_end:
        period_start, period_end = period_end, period_start
    bounds_start, bounds_end = period_bounds(
        today=period_end, start=period_start, end=period_end
    )
    with SessionLocal() as session:
        data = analytics_overview(session, start=period_start, end=period_end)
        deals = deals_summary(session, start=bounds_start, end=bounds_end)
    return templates.TemplateResponse(
        request=request,
        name="analytics.html",
        context={
            "data": {**data, "deals": deals},
            "shutdown_token": shutdown_token(request),
            "today": period_end,
            "this_year_start": date(period_end.year, 1, 1),
            "last_year_start": date(period_end.year - 1, 1, 1),
            "last_year_end": date(period_end.year - 1, 12, 31),
        },
    )


@router.get("/tasks", name="web_tasks")
def tasks_page(
    request: Request,
    q: str = "",
    status: str = "active",
    period: str = "all",
    task_type: str = "",
    view: str = "list",
    scale: str = "week",
    anchor: str = "",
    gstatus: str = "all",
):
    filters = TaskFilter.from_query(q=q, status=status, period=period, task_type=task_type)
    view = view if view in {"list", "kanban", "gantt"} else "list"
    gstatus = gstatus if gstatus in {code for code, _ in GANTT_STATUS_OPTIONS} else "all"
    anchor_date = None
    if anchor:
        try:
            anchor_date = date.fromisoformat(anchor)
        except ValueError:
            anchor_date = None
    with SessionLocal() as session:
        directory = task_directory(session, filters) if view == "list" else None
        board = task_board(session, filters) if view == "kanban" else None
        gantt = (
            task_gantt(session, filters, scale=scale, anchor=anchor_date, gstatus=gstatus)
            if view == "gantt"
            else None
        )
    base = {"q": filters.q, "period": filters.period, "task_type": filters.task_type}
    counts = (directory or board or gantt).counts
    gantt_scale_urls: dict[str, str] = {}
    gantt_prev_url = gantt_next_url = gantt_today_url = ""
    if gantt is not None:
        gantt_base = {**base, "gstatus": gstatus}
        gantt_scale_urls = {
            code: "/tasks?" + urlencode({**gantt_base, "view": "gantt", "scale": code})
            for code, _ in GANTT_SCALES
        }
        gantt_prev_url = "/tasks?" + urlencode(
            {**gantt_base, "view": "gantt", "scale": gantt.scale, "anchor": gantt.prev_anchor.isoformat()}
        )
        gantt_next_url = "/tasks?" + urlencode(
            {**gantt_base, "view": "gantt", "scale": gantt.scale, "anchor": gantt.next_anchor.isoformat()}
        )
        gantt_today_url = "/tasks?" + urlencode({**gantt_base, "view": "gantt", "scale": gantt.scale})
    return render_page(
        request,
        "tasks.html",
        {
            "directory": directory,
            "board": board,
            "gantt": gantt,
            "counts": counts,
            "view": view,
            "filter": filters,
            "status_options": STATUS_OPTIONS,
            "period_options": PERIOD_OPTIONS,
            "type_options": TYPE_OPTIONS,
            "gantt_scales": GANTT_SCALES,
            "gantt_status_options": GANTT_STATUS_OPTIONS,
            "gstatus": gstatus,
            "gantt_scale_urls": gantt_scale_urls,
            "gantt_prev_url": gantt_prev_url,
            "gantt_next_url": gantt_next_url,
            "gantt_today_url": gantt_today_url,
            "list_url": "/tasks?" + urlencode({**base, "view": "list"}),
            "kanban_url": "/tasks?" + urlencode({**base, "view": "kanban"}),
            "gantt_url": "/tasks?" + urlencode({**base, "view": "gantt"}),
        },
    )


@router.get("/calendar", name="web_calendar")
def calendar_page(request: Request, month: str = ""):
    with SessionLocal() as session:
        view = calendar_overview(session, month=month or None)
    return templates.TemplateResponse(
        request=request,
        name="calendar.html",
        context={
            "view": view,
            "weekdays": WEEKDAYS,
            "task_type_labels": TASK_TYPE_LABELS,
            "shutdown_token": shutdown_token(request),
        },
    )


@router.get("/policies", name="web_policies")
def policies_page(
    request: Request,
    q: str = "",
    insurer: str = "",
    status: str = "",
    payment: str = "",
    expiry: str = "all",
    end_before: str = "",
):
    filters = PolicyFilter.from_query(
        q=q, insurer=insurer, status=status, payment=payment, expiry=expiry, end_before=end_before
    )
    with SessionLocal() as session:
        directory = policy_directory(session, filters)
    return templates.TemplateResponse(
        request=request,
        name="policies.html",
        context={
            "directory": directory,
            "filter": filters,
            "status_options": list(POLICY_STATUS_LABELS.items()),
            "payment_options": list(PAYMENT_STATUS_LABELS.items()),
            "expiry_options": EXPIRY_OPTIONS,
            "shutdown_token": shutdown_token(request),
        },
    )


@router.get("/documents", name="web_documents")
def documents_page(
    request: Request,
    client: str = "",
    vehicle: str = "",
    document_type: str = "",
    current: str = "",
):
    filters = DocumentFilter.from_query(
        client=client, vehicle=vehicle, document_type=document_type, current=current
    )
    with SessionLocal() as session:
        directory = document_directory(session, filters)
    return templates.TemplateResponse(
        request=request,
        name="documents.html",
        context={
            "directory": directory,
            "filter": filters,
            "shutdown_token": shutdown_token(request),
        },
    )


@router.get("/settings/integrations", name="web_integrations")
def integrations_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="integrations.html", context={"shutdown_token": shutdown_token(request)}
    )




@router.get("/settings/reasons", name="web_reasons")
def refusal_reasons_page(request: Request):
    with SessionLocal() as session:
        reasons = list_refusal_reasons(session)
    return templates.TemplateResponse(
        request=request,
        name="reasons.html",
        context={"reasons": reasons, "shutdown_token": shutdown_token(request)},
    )


@router.get("/settings/import", name="web_import")
def import_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="import.html", context={"shutdown_token": shutdown_token(request)}
    )


@router.get("/settings/templates", name="web_templates")
def templates_page(request: Request):
    with SessionLocal() as session:
        rows = list_templates(session)
    return templates.TemplateResponse(
        request=request,
        name="templates.html",
        context={
            "templates": rows,
            "variables": VARIABLES,
            "shutdown_token": shutdown_token(request),
        },
    )

@router.get("/settings/data", name="web_data")
def data_page(request: Request):
    return templates.TemplateResponse(
        request=request, name="data.html", context={"shutdown_token": shutdown_token(request)}
    )
