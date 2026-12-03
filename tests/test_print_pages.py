"""Print views for the commercial offer and the policy (browser «Save as PDF»)."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def _request():
    return SimpleNamespace(
        id=uuid4(), title="ОСАГО — Иванов", client_name="Иванов Иван",
        insurance_type="osago", status="underwriting",
        start_date=date(2026, 12, 4), end_date=date(2027, 12, 3),
        comment="Тестовый комментарий",
    )


def _offer():
    return SimpleNamespace(
        insurer_name="Тестовая СК", product_name="ОСАГО",
        premium_amount=Decimal("5000.00"), currency="RUB", status="offered",
    )


def _policy():
    return {
        "id": uuid4(), "client_name": "Иванов Иван", "insurer_name": "Тестовая СК",
        "product_name": "ОСАГО", "policy_number": "1234567890",
        "status_label": "Выдан", "payment_label": "Оплачен", "source_label": "Полис CRM",
        "issued_at": date(2026, 12, 1), "start_date": date(2026, 12, 2),
        "end_date": date(2027, 12, 1), "premium_text": "5 000", "currency": "RUB",
        "commission_amount": Decimal("500.00"), "commission_text": "500",
        "vehicle_name": "Lada Vesta", "request_title": "ОСАГО — Иванов",
        "notes": "Примечание",
    }


def test_print_request_lists_offers(monkeypatch):
    monkeypatch.setattr(web, "get_request", lambda session, identifier: _request())
    monkeypatch.setattr(web, "list_request_quotes", lambda session, identifier: [_offer()])
    response = TestClient(api.app).get(f"/print/requests/{uuid4()}")
    assert response.status_code == 200
    body = response.text
    assert "коммерческое предложение" in body and "ОСАГО — Иванов" in body
    assert "Иванов Иван" in body and "Тестовая СК" in body
    assert "5 000,00 RUB" in body and "Предложено" in body
    assert "Печать / Сохранить в PDF" in body and "print.js?v=20261202-1" in body


def test_print_policy_shows_the_policy(monkeypatch):
    monkeypatch.setattr(web, "get_policy_detail", lambda session, identifier: _policy())
    response = TestClient(api.app).get(f"/print/policies/{uuid4()}")
    assert response.status_code == 200
    body = response.text
    assert "Тестовая СК" in body and "1234567890" in body
    assert "Lada Vesta" in body and "01.12.2026" in body and "5 000 RUB" in body
    assert "Примечание" in body and "print.css?v=20261202-1" in body


def test_print_pages_return_404_for_unknown_records(monkeypatch):
    monkeypatch.setattr(web, "get_request", lambda session, identifier: None)
    monkeypatch.setattr(web, "get_policy_detail", lambda session, identifier: None)
    assert TestClient(api.app).get(f"/print/requests/{uuid4()}").status_code == 404
    assert TestClient(api.app).get(f"/print/policies/{uuid4()}").status_code == 404


def test_print_button_calls_the_browser_print():
    script = (WEB / "static" / "print.js").read_text(encoding="utf-8")
    assert "window.print()" in script and "button.addEventListener" in script


def test_request_and_policy_pages_link_to_print():
    page = (WEB / "templates" / "request_page.html").read_text(encoding="utf-8")
    assert 'href="/print/requests/{{ request_id }}"' in page
    drawer = (WEB / "static" / "policy-drawer.js").read_text(encoding="utf-8")
    assert "/print/policies/' + policy.id" in drawer
