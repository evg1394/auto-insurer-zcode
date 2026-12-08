"""Customer 360°: redirect, page rendering and the pure pieces behind it."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.services.client_360 import (
    ClientOverview,
    CoverageItem,
    PolicyTile,
    QuoteRow,
    TimelineEvent,
    _client_name,
    _coverage,
    _policy_tiles,
    _timeline,
)

ROOT_TEMPLATE = "client_360.html"
ROOT = Path(__file__).resolve().parents[1]


def test_client_name_handles_people_and_organizations():
    person = SimpleNamespace(client_type="person", last_name="Иванов", first_name="Иван",
                             middle_name="Петрович", organization_name=None)
    organization = SimpleNamespace(client_type="organization", last_name=None, first_name=None,
                                    middle_name=None, organization_name="ООО «Ромашка»")
    assert _client_name(person) == "Иванов Иван Петрович"
    assert _client_name(organization) == "ООО «Ромашка»"


def test_policy_tiles_split_active_and_archive_and_calculate_progress():
    today = date(2026, 11, 18)
    active = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), insurer_name="Согласие", product_name="КАСКО",
        policy_number="K-1", status="active", payment_status="paid",
        start_date=date(2026, 1, 1), end_date=date(2027, 1, 1),
        premium_amount=Decimal(10000), commission_amount=None, vehicle_name=None, days_left=44,
    )
    expired = SimpleNamespace(
        id=uuid4(), request_id=None, insurer_name="Альфа", product_name="Ипотека",
        policy_number=None, status="expired", payment_status="paid",
        start_date=date(2025, 1, 1), end_date=date(2026, 1, 1),
        premium_amount=Decimal(5000), commission_amount=Decimal(500), vehicle_name=None, days_left=-321,
    )
    tiles, archive = _policy_tiles([active, expired], today)
    assert len(tiles) == 1 and len(archive) == 1
    assert tiles[0].tone == "warn" and 0 < tiles[0].progress < 100
    assert tiles[0].premium_text == "10 000,00" and tiles[0].commission_text is None
    assert archive[0].tone == "muted" and archive[0].status_label == "Истёк"


def test_coverage_uses_active_policies_only():
    request = SimpleNamespace(id="r1", insurance_type="osago")
    covered = SimpleNamespace(request_id="r1", status="active")
    cancelled = SimpleNamespace(request_id="r2", status="cancelled")
    items = _coverage([request], [covered, cancelled])
    assert [item.label for item in items][:3] == ["ОСАГО", "КАСКО", "Ипотека"]
    assert items[0].has is True and items[1].has is False


def test_timeline_sorted_newest_first_and_accepts_prepared_quote_rows():
    from datetime import datetime

    from auto_insurer.services.client_360 import QuoteRow

    quote = QuoteRow(
        "Согласие", "КАСКО", "42 000,00", "offered", "Предложено", "r1",
        datetime(2026, 11, 18, 10),
    )
    events = _timeline("c1", [], [], [], [], [], [quote], [])
    assert [event.kind for event in events] == ["quote"]
    assert events[0].when == date(2026, 11, 18)
    assert events[0].title == "Согласие · 42 000,00 ₽"

    without_date = QuoteRow("Альфа", None, "1 000,00", "offered", "Предложено", "r2")
    assert _timeline("c1", [], [], [], [], [], [without_date], [])[0].when is None


def test_timeline_is_sorted_newest_first():
    requests = [SimpleNamespace(
        id="r1", title="ОСАГО — Иванов", created_at=__import__("datetime").datetime(2026, 11, 10, 12),
        insurance_type="osago", status="draft",
    )]
    policies = [SimpleNamespace(
        issued_at=date(2026, 11, 12), insurer_name="Росгосстрах", product_name="ОСАГО",
        premium_amount=Decimal("8450.50"), request_id="r1",
    )]
    events = _timeline("c1", requests, policies, [], [], [], [])
    assert [event.kind for event in events] == ["policy", "request"]
    assert events[0].when == date(2026, 11, 12)


def _overview():
    client_id = uuid4()
    request_id = uuid4()
    client = SimpleNamespace(
        id=client_id, client_type="person", last_name="Иванов", first_name="Иван",
        middle_name="Петрович", birth_date=date(1990, 5, 17), passport_series="4512",
        passport_number="345678", passport_issued_by="ОВД", organization_name=None,
        tax_id=None,
        contacts=[SimpleNamespace(contact_type="phone", value="+7 999 000-00-00", is_primary=True)],
    )
    policy = PolicyTile(
        id=uuid4(), insurer_name="Росгосстрах", product_name="ОСАГО",
        policy_number="XXX 0123456789", status="active", status_label="Действует",
        payment_status="paid", start_date=date(2026, 1, 1), end_date=date(2026, 12, 31),
        premium_amount=Decimal("8450.50"), commission_amount=Decimal("1690.10"),
        premium_text="8 450,50", commission_text="1 690,10", vehicle_name="Toyota Camry",
        days_left=43, progress=88, tone="warn", request_id=request_id,
    )
    return ClientOverview(
        client=client, name="Иванов Иван Петрович", client_type_label="Физическое лицо",
        contacts=list(client.contacts), primary_phone="+7 999 000-00-00", addresses=[],
        licenses=[], vehicles=[], documents=[], document_labels={},
        policies_active=[policy], policies_archive=[], tasks=[], requests=[],
        timeline=[TimelineEvent(date(2026, 11, 12), "policy", "Полис", "Росгосстрах · ОСАГО")],
        coverage=[CoverageItem("ОСАГО", True), CoverageItem("КАСКО", False)],
        quotes=[QuoteRow("Согласие", "КАСКО", "42 000,00", "offered", "Предложено", request_id)],
        premium_text="8 450,50", commission_text="1 690,10", active_policies_count=1,
        open_tasks_count=0, next_step=None, next_step_days=None, today=date(2026, 11, 18),
    )


def test_page_renders_the_three_columns(monkeypatch):
    overview = _overview()
    monkeypatch.setattr(web, "client_overview", lambda session, client_id: overview)
    response = TestClient(api.app).get(f"/clients/{overview.client.id}")
    assert response.status_code == 200
    body = response.text
    assert "Иванов Иван Петрович" in body
    assert "XXX 0123456789" in body and "8 450,50" in body
    assert "Покрытие" in body and "Лента событий" in body and "Следующее действие" in body
    assert f"/clients?open={overview.client.id}&amp;edit=1" in body
    assert "/static/client-360.js" in body
    assert 'class="nav-item active" href="/clients"' in body
    assert "Тема № 4 — Обсидиан и шампань" in body


def test_page_returns_404_for_unknown_client(monkeypatch):
    monkeypatch.setattr(web, "client_overview", lambda session, client_id: None)
    response = TestClient(api.app).get(f"/clients/{uuid4()}")
    assert response.status_code == 404


def test_plain_client_link_redirects_to_the_360_page():
    client_id = uuid4()
    response = TestClient(api.app).get(f"/clients?open={client_id}", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"] == f"/clients/{client_id}"


def test_edit_and_request_links_still_open_the_full_dialog(monkeypatch):
    monkeypatch.setattr(web, "list_clients", lambda session, **kwargs: [])
    client_id = uuid4()
    response = TestClient(api.app).get(f"/clients?open={client_id}&edit=1")
    assert response.status_code == 200
    assert "/static/task-ui.js" in response.text
    assert "client-modal" in response.text


def test_template_has_no_external_assets():
    from pathlib import Path

    page = (Path(__file__).resolve().parents[1] / "src/auto_insurer/web/templates" / ROOT_TEMPLATE).read_text(
        encoding="utf-8"
    )
    assert "http://" not in page and "https://" not in page
    assert "app.css') }}?v=20261207-11" in page
    assert "????" not in page


def test_header_keeps_the_page_margins():
    """The sticky header is full-bleed, but its content lines up with the cards below."""
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    header = next(line for line in css.splitlines() if line.startswith(".client360-header {"))
    assert "margin: 0 calc(-1 * var(--content-pad" in header
    assert "padding: 14px var(--content-pad" in header
    assert "--content-pad: 34px" in css  # the default page padding
    assert css.count("--content-pad:") >= 3  # default, narrow screens and gloss


def test_vehicle_and_policy_lists_scroll_instead_of_growing():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    objects = next(line for line in css.splitlines() if line.startswith(".client360-objects {"))
    assert "max-height: 300px" in objects and "overflow-y: auto" in objects
    policies = next(line for line in css.splitlines() if line.startswith(".policy-grid {"))
    assert "max-height: 380px" in policies and "overflow-y: auto" in policies


def test_client_card_shows_the_comment_and_imported_deals():
    page = (ROOT / "src/auto_insurer/web/templates/client_360.html").read_text(encoding="utf-8")
    assert "overview.client.comment" in page
    assert "overview.deals" in page and "Сделки" in page
