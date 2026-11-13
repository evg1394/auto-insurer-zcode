"""Client message: wording, ordering, safe text-only UI, API mapping."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.services import client_messages as cm

JS = (Path(__file__).resolve().parents[1] / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")


def _offers():
    return [
        {"insurer_name": "Альфа", "product_name": "ОСАГО", "premium_amount": Decimal("8450.50"),
         "valid_until": datetime(2026, 11, 20)},
        {"insurer_name": "Бета", "product_name": None, "premium_amount": Decimal(9000), "valid_until": None},
    ]


def test_message_lists_offers_period_and_greets_by_name():
    text = cm.build_client_message(
        first_name="Иван", middle_name="Петрович", request_title="ОСАГО Toyota",
        start_date=date(2026, 12, 1), end_date=date(2027, 11, 30), offers=_offers(),
    )
    assert text.startswith("Здравствуйте, Иван Петрович!")
    assert "1. Альфа — 8 450.50 ₽ (ОСАГО), действует до 20.11.2026" in text
    assert "2. Бета — 9 000 ₽" in text
    assert "Период страхования: с 01.12.2026 по 30.11.2027." in text


def test_message_without_name_and_dates():
    text = cm.build_client_message(
        first_name=None, middle_name=None, request_title="Т", start_date=None, end_date=None,
        offers=_offers()[1:],
    )
    assert text.startswith("Здравствуйте!") and "Период" not in text


def test_only_active_offers_cheapest_first_in_query():
    from sqlalchemy.dialects import postgresql

    captured = []

    class Session:
        def get(self, model, key):
            return SimpleNamespace(client_id=uuid4(), title="Т", start_date=None, end_date=None,
                                   first_name="А", middle_name=None)

        def scalars(self, statement):
            captured.append(str(statement.compile(dialect=postgresql.dialect())))
            return SimpleNamespace(all=list)

    assert cm.get_request_client_message(Session(), uuid4()) == {"offers": 0, "text": ""}
    assert "premium_amount ASC" in captured[0] and "insurance_quotes.status IN" in captured[0]


def test_api_maps_missing_request_and_no_offers(monkeypatch):
    api.app.dependency_overrides[get_session] = lambda: object()
    client = TestClient(api.app)
    url = f"/api/requests/{uuid4()}/client-message"
    try:
        monkeypatch.setattr(api, "get_request_client_message", lambda *a: None)
        assert client.get(url).status_code == 404
        monkeypatch.setattr(api, "get_request_client_message", lambda *a: {"offers": 0, "text": ""})
        assert client.get(url).status_code == 409
        monkeypatch.setattr(api, "get_request_client_message", lambda *a: {"offers": 1, "text": "Привет"})
        assert client.get(url).json() == {"offers": 1, "text": "Привет"}
    finally:
        api.app.dependency_overrides.clear()


def test_ui_shows_message_as_plain_text_in_readonly_textarea():
    assert "/client-message" in JS and "data-client-message" in JS
    assert "area.value = result.text" in JS and "area.readOnly = true" in JS
