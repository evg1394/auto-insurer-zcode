"""Analytics page: totals, monthly premium, insurers, products, renewals, commission."""
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api, web
from auto_insurer.services.analytics import analytics_overview, money

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class _Result:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return self._rows

    def one(self):
        return self._rows[0]


class ScriptedSession:
    """Feeds the service in its call order: seven scalars and five execute calls."""

    def __init__(self, scalars, results):
        self._scalars = list(scalars)
        self._results = list(results)
        self._scalar_index = 0
        self._execute_index = 0

    def scalar(self, statement):
        value = self._scalars[self._scalar_index]
        self._scalar_index += 1
        return value

    def execute(self, statement):
        rows = self._results[self._execute_index]
        self._execute_index += 1
        return _Result(rows)


def _session(scalars=None, results=None):
    return ScriptedSession(
        scalars=scalars or [3, 1, 4, 1, 1, 2, 3, 0],
        results=results or [
            [(Decimal(25500), 3)],
            [(Decimal(5100), Decimal(25500))],
            [(date(2026, 10, 5), Decimal(8500)), (date(2026, 10, 20), Decimal(8500)),
             (date(2026, 11, 3), Decimal(8500))],
            [],
            [("Росгосстрах", 2, Decimal(17000), Decimal(3400)),
             ("Согласие", 1, Decimal(8500), Decimal(1700))],
            [("ОСАГО", 3, Decimal(25500), Decimal(5100))],
        ],
    )


def test_money_formatting_is_russian():
    assert money(Decimal("1234567.5")) == "1 234 567,50"
    assert money(None) == "0,00"


def test_overview_builds_totals_months_and_groups():
    data = analytics_overview(_session(), today=date(2026, 11, 17))
    assert data["totals"]["active_policies"] == 3
    assert data["totals"]["premium_12m"] == "25 500,00"
    assert data["totals"]["average_premium"] == "8 500,00"
    assert data["totals"]["open_requests"] == 1
    assert data["totals"]["conversion"] == 25
    assert data["totals"]["commission_12m"] == "5 100,00"
    assert data["totals"]["commission_rate"] == 20
    assert len(data["monthly"]) == 12
    assert data["monthly"][-1]["label"] == "ноя 26"
    assert data["monthly"][-1]["policies"] == 1
    assert data["monthly"][-1]["height"] == 50
    assert data["monthly"][-2]["height"] == 100
    assert data["insurers"][0] == {
        "name": "Росгосстрах", "policies": 2, "premium": "17 000,00",
        "commission": "3 400,00", "share": 67,
    }
    assert data["products"][0]["share"] == 100
    assert data["products"][0]["commission"] == "5 100,00"
    assert data["renewals"] == {"30": 1, "60": 2, "90": 3}
    assert data["refusals"] == {"rows": [], "total": 0, "without_reason": 0}
    assert data["period"] == "дек 25 — ноя 26"


def test_zero_premium_does_not_divide_by_zero():
    session = ScriptedSession(
        scalars=[0, 0, 0, 0, 0, 0, 0, 0],
        results=[[(0, 0)], [(0, 0)], [], [], [], []],
    )
    data = analytics_overview(session, today=date(2026, 11, 17))
    assert data["totals"]["average_premium"] == "0,00"
    assert data["totals"]["conversion"] == 0
    assert data["totals"]["commission_12m"] == "0,00"
    assert data["totals"]["commission_rate"] == 0
    assert all(item["height"] == 0 for item in data["monthly"])


def test_period_can_span_past_years():
    data = analytics_overview(
        _session(), start=date(2024, 1, 1), end=date(2025, 12, 31)
    )
    assert len(data["monthly"]) == 24
    assert data["monthly"][0]["label"] == "янв 24"
    assert data["monthly"][-1]["label"] == "дек 25"
    assert data["period"] == "янв 24 — дек 25"
    assert data["period_start"] == "2024-01-01"
    assert data["period_end"] == "2025-12-31"


def test_page_renders_the_numbers(monkeypatch):
    payload = {
        "totals": {"active_policies": 3, "premium_12m": "25 500,00", "average_premium": "8 500,00",
                   "open_requests": 1, "conversion": 25, "commission_12m": "5 100,00",
                   "commission_rate": 20},
        "monthly": [
            {"label": "окт 26", "policies": 2, "premium": "17 000,00", "premium_value": 17000.0,
             "height": 100},
            {"label": "ноя 26", "policies": 1, "premium": "8 500,00", "premium_value": 8500.0,
             "height": 50},
        ],
        "insurers": [{"name": "Росгосстрах", "policies": 2, "premium": "17 000,00",
                      "commission": "3 400,00", "share": 67}],
        "products": [{"name": "ОСАГО", "policies": 3, "premium": "25 500,00",
                      "commission": "5 100,00", "share": 100}],
        "renewals": {"30": 1, "60": 2, "90": 3},
        "refusals": {
            "rows": [{"label": "Слишком дорого", "count": 2, "share": 67}],
            "total": 3, "without_reason": 1,
        },
        "period": "дек 25 — ноя 26",
        "period_start": "2025-12-01",
        "period_end": "2026-11-17",
        "deals": {"count": 2, "ever_count": 2, "priced": 2, "premium": "12 000,00", "average": "6 000,00"},
    }
    monkeypatch.setattr(web, "analytics_overview", lambda session, **kwargs: payload)
    monkeypatch.setattr(
        web, "deals_summary",
        lambda session, **kwargs: payload["deals"],
    )
    response = TestClient(api.app).get("/analytics")
    assert response.status_code == 200
    body = response.text
    assert "25 500,00" in body and "Росгосстрах" in body and "ОСАГО" in body
    assert "5 100,00" in body and "20%" in body
    assert "окт 26" in body and "дек 25 — ноя 26" in body


def test_every_page_links_to_analytics():
    for name in ("index.html", "clients.html", "pipeline.html", "integrations.html", "data.html"):
        page = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert 'href="/analytics"' in page, f"{name} has no analytics link"


def test_analytics_page_has_no_external_scripts():
    page = (WEB / "templates" / "analytics.html").read_text(encoding="utf-8")
    assert "http://" not in page and "https://" not in page
    assert "data-theme-open" in page and "data-exit" in page


def test_analytics_page_has_period_controls_and_deals():
    page = (WEB / "templates" / "analytics.html").read_text(encoding="utf-8")
    assert 'name="start"' in page and 'name="end"' in page
    assert "Этот год" in page and "Прошлый год" in page
    assert "Сделки из импорта" in page and "data.deals" in page
    assert "repeat({{ data.monthly|length }}" in page
