from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

from jinja2 import Environment, FileSystemLoader

from auto_insurer.services.dashboard import ACTIVE_STAGES, build_sales_overview

TODAY = date(2026, 11, 11)
TEMPLATES = Path(__file__).resolve().parents[1] / "src/auto_insurer/web/templates"


def _request(identifier, status, title="Заявка"):
    return {"id": identifier, "client_id": "c-" + identifier, "status": status, "title": title}


def _policy(number, end_date, request_id="r1"):
    return {"policy_number": number, "insurer_name": "Ингосстрах", "end_date": end_date,
            "client_id": "c1", "request_id": request_id}


def test_stage_counts_cover_every_active_stage_and_ignore_closed_requests():
    requests = [_request("a", "draft"), _request("b", "draft"), _request("c", "calculating"),
                _request("d", "issued"), _request("e", "refused"), _request("f", "cancelled")]
    overview = build_sales_overview(requests, {}, [], TODAY)
    assert [stage["status"] for stage in overview["stages"]] == [s for s, _ in ACTIVE_STAGES]
    counts = {stage["status"]: stage["count"] for stage in overview["stages"]}
    assert counts["draft"] == 2 and counts["calculating"] == 1 and counts["underwriting"] == 0
    assert overview["active_total"] == 3


def test_awaiting_payment_lists_longest_waiting_first_and_unknown_date_last():
    requests = [_request("a", "awaiting_payment"), _request("b", "awaiting_payment"),
                _request("c", "awaiting_payment"), _request("d", "calculating")]
    sent = {"a": date(2026, 11, 9), "b": date(2026, 11, 1)}
    overview = build_sales_overview(requests, sent, [], TODAY)
    items = overview["awaiting"]["items"]
    assert [i["request_id"] for i in items] == ["b", "a", "c"]
    assert [i["days_waiting"] for i in items] == [10, 2, None]
    assert overview["awaiting"]["count"] == 3


def test_expiring_policies_window_is_today_through_thirty_days_sorted_by_urgency():
    policies = [
        _policy("far", date(2026, 12, 12)),      # 31 days: outside
        _policy("edge", date(2026, 12, 11)),     # 30 days: inside
        _policy("today", TODAY),                 # 0 days: inside
        _policy("past", date(2026, 11, 10)),     # already ended: outside
        _policy("soon", date(2026, 11, 20)),
    ]
    overview = build_sales_overview([], {}, policies, TODAY)
    assert [p["policy_number"] for p in overview["expiring"]["items"]] == ["today", "soon", "edge"]
    assert [p["days_left"] for p in overview["expiring"]["items"]] == [0, 9, 30]
    assert overview["expiring"]["count"] == 3


def test_lists_are_limited_but_counts_are_not():
    requests = [_request(str(i), "awaiting_payment") for i in range(8)]
    policies = [_policy(str(i), date(2026, 11, 12 + i)) for i in range(8)]
    overview = build_sales_overview(requests, {}, policies, TODAY)
    assert overview["awaiting"]["count"] == 8 and len(overview["awaiting"]["items"]) == 5
    assert overview["expiring"]["count"] == 8 and len(overview["expiring"]["items"]) == 5


def test_empty_data_gives_zeroes_not_errors():
    overview = build_sales_overview([], {}, [], TODAY)
    assert overview["active_total"] == 0
    assert overview["awaiting"] == {"count": 0, "items": []}
    assert overview["expiring"]["count"] == 0


def _render(sales):
    env = Environment(loader=FileSystemLoader(TEMPLATES))
    env.globals["url_for"] = lambda _name, path="": "/static" + path
    return env.get_template("index.html").render(
        tasks=[], clients=[], sales=sales, request=NS(url=NS(path="/")), app_name="Auto Insurer CRM"
    )


def test_dashboard_renders_sales_with_links_and_empty_states():
    empty = _render(build_sales_overview([], {}, [], TODAY))
    assert "Продажи в работе: 0" in empty
    assert "Нет заявок, ожидающих оплаты." in empty
    assert "полисы не заканчиваются" in empty

    sales = build_sales_overview(
        [_request("r9", "awaiting_payment", "ОСАГО Toyota")],
        {"r9": date(2026, 11, 9)},
        [_policy("123", date(2026, 11, 15), "r7")],
        TODAY,
    )
    for item in sales["awaiting"]["items"] + sales["expiring"]["items"]:
        item["client_name"] = "Иванов Пётр"
    html = _render(sales)
    assert 'href="/requests/r9"' in html and "ждём 2 дн." in html
    assert 'href="/requests/r7"' in html and "через 4 дн." in html
    assert 'class="sales-stage" href="/pipeline"' in html


class _Rows(list):
    def all(self):
        return list(self)


class _RecordingSession:
    """Captures every statement so we can compile it for PostgreSQL without a database."""

    def __init__(self):
        self.statements = []

    def execute(self, statement):
        self.statements.append(statement)
        if len(self.statements) == 1:  # the requests query: one request awaiting a decision
            return _Rows([NS(id="r1", client_id="c1", status="awaiting_payment", title="ОСАГО")])
        return _Rows()

    def scalars(self, statement):
        self.statements.append(statement)
        return []


def test_queries_compile_for_postgresql():
    from sqlalchemy.dialects import postgresql

    from auto_insurer.services.dashboard import get_sales_overview

    session = _RecordingSession()
    overview = get_sales_overview(session, TODAY)
    assert overview["awaiting"]["count"] == 1
    assert len(session.statements) == 4  # requests, offers, policies, client names
    for statement in session.statements:
        compiled = str(statement.compile(dialect=postgresql.dialect()))
        assert compiled.startswith("SELECT")


def test_dashboard_page_survives_a_failing_overview():
    import inspect

    from auto_insurer import web

    source = inspect.getsource(web.home)
    assert "except Exception" in source and "sales = None" in source
    assert "Продажи в работе" not in _render(None)


def _p(pid, end, client="c1", vehicle=None, product=None):
    return {"id": pid, "client_id": client, "vehicle_id": vehicle, "product_name": product, "end_date": end}


def test_renewed_policy_is_recognised_conservatively():
    from datetime import date

    from auto_insurer.services.dashboard import is_renewed

    old = _p("a", date(2026, 12, 1), vehicle="v1")
    assert is_renewed(old, [_p("b", date(2027, 12, 1), vehicle="v1")]) is True
    assert is_renewed(old, [_p("b", date(2027, 12, 1), vehicle="v2")]) is False  # other car
    assert is_renewed(old, [_p("b", date(2027, 12, 1), client="c2", vehicle="v1")]) is False  # other client
    assert is_renewed(old, [_p("b", date(2026, 11, 20), vehicle="v1")]) is False  # not later
    assert is_renewed(old, [_p("a", date(2027, 12, 1), vehicle="v1")]) is False  # itself
    no_car = _p("a", date(2026, 12, 1), product="Квартира")
    assert is_renewed(no_car, [_p("b", date(2027, 12, 1), product="Квартира")]) is True
    assert is_renewed(no_car, [_p("b", date(2027, 12, 1), product="ОСАГО")]) is False


def test_same_car_different_product_does_not_hide_a_renewal():
    from datetime import date

    from auto_insurer.services.dashboard import is_renewed

    osago = _p("a", date(2026, 12, 1), vehicle="v1", product="ОСАГО")
    # КАСКО on the same car is a different product and must not hide the ОСАГО renewal.
    assert is_renewed(osago, [_p("b", date(2027, 12, 1), vehicle="v1", product="КАСКО")]) is False
    # The same product on the same car hides the expiring policy.
    assert is_renewed(osago, [_p("b", date(2027, 12, 1), vehicle="v1", product="ОСАГО")]) is True


def test_renewed_policy_leaves_the_expiring_list():
    from datetime import date

    today = date(2026, 11, 13)
    base = {"policy_number": "1", "insurer_name": "X", "client_id": "c", "request_id": None}
    overview = build_sales_overview(
        [], {}, [dict(base, end_date=date(2026, 12, 1), renewed=True),
                 dict(base, end_date=date(2026, 12, 2))], today)
    assert overview["expiring"]["count"] == 1
