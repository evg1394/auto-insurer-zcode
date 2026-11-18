"""Client card workspace: the client's policies and request history."""
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import IssuedPolicy, Vehicle
from auto_insurer.services.client_card import list_client_history, list_client_policies

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class _All:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, *, client=None, policies=(), vehicles=(), history=()):
        self.client = client
        self.policies = policies
        self.vehicles = vehicles
        self.history = history

    def get(self, model, key):
        return self.client

    def scalars(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        if entity is IssuedPolicy:
            return _All(self.policies)
        if entity is Vehicle:
            return _All(self.vehicles)
        return _All([])

    def execute(self, statement):
        return _Rows(self.history)


def _policy(**overrides):
    values = {
        "id": uuid4(), "request_id": uuid4(), "client_id": uuid4(), "vehicle_id": uuid4(),
        "quote_id": None, "insurer_name": "Росгосстрах", "product_name": "ОСАГО",
        "policy_number": "XXX 0123456789", "status": "issued", "payment_status": "paid",
        "premium_amount": Decimal("8450.50"), "commission_amount": Decimal("1690.10"),
        "currency": "RUB",
        "issued_at": date(2026, 11, 20), "start_date": date(2026, 12, 1),
        "end_date": date(2027, 11, 30), "notes": None,
        "created_at": datetime(2026, 11, 20, tzinfo=UTC),
        "updated_at": datetime(2026, 11, 20, tzinfo=UTC),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_policies_are_listed_with_vehicle_and_days_left():
    vehicle = SimpleNamespace(id=uuid4(), make="Toyota", model="Camry", year=2018,
                              registration_number="А123ВС77")
    policy = _policy(vehicle_id=vehicle.id)
    session = FakeSession(client=object(), policies=[policy], vehicles=[vehicle])
    result = list_client_policies(session, uuid4(), today=date(2027, 11, 20))
    assert len(result) == 1
    assert result[0].insurer_name == "Росгосстрах"
    assert result[0].vehicle_name == "Toyota Camry А123ВС77"
    assert result[0].days_left == 10
    assert result[0].premium_amount == Decimal("8450.50")


def test_unknown_client_has_no_policies_or_history():
    session = FakeSession(client=None)
    assert list_client_policies(session, uuid4()) is None
    assert list_client_history(session, uuid4()) is None


def test_history_maps_rows_with_request_titles():
    history = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), from_status="draft", to_status="calculating",
        source="manual", changed_at=datetime(2026, 11, 17, 10, 0, tzinfo=UTC),
    )
    session = FakeSession(client=object(), history=[(history, "ОСАГО — Иванов")])
    result = list_client_history(session, uuid4())
    assert len(result) == 1
    assert result[0].request_title == "ОСАГО — Иванов"
    assert result[0].to_status == "calculating"


def test_api_returns_404_for_an_unknown_client(monkeypatch):
    api.app.dependency_overrides[get_session] = lambda: object()
    monkeypatch.setattr(api, "list_client_policies", lambda *args, **kwargs: None)
    monkeypatch.setattr(api, "list_client_history", lambda *args, **kwargs: None)
    client = TestClient(api.app)
    try:
        assert client.get(f"/api/clients/{uuid4()}/policies").status_code == 404
        assert client.get(f"/api/clients/{uuid4()}/history").status_code == 404
    finally:
        api.app.dependency_overrides.clear()


def test_api_returns_the_card_blocks(monkeypatch):
    client_id = uuid4()
    policy = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), insurer_name="Росгосстрах", product_name="ОСАГО",
        policy_number=None, status="issued", payment_status="unpaid",
        premium_amount=Decimal("8450.50"), commission_amount=Decimal("1690.10"),
        currency="RUB", issued_at=date(2026, 11, 20),
        start_date=date(2026, 12, 1), end_date=date(2027, 11, 30), vehicle_name=None,
        days_left=377,
    )
    entry = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), request_title="ОСАГО", from_status=None,
        to_status="draft", source="manual", changed_at=datetime(2026, 11, 17, tzinfo=UTC),
    )
    api.app.dependency_overrides[get_session] = lambda: object()
    monkeypatch.setattr(api, "list_client_policies", lambda session, cid: [policy])
    monkeypatch.setattr(api, "list_client_history", lambda session, cid, **kwargs: [entry])
    client = TestClient(api.app)
    try:
        policies = client.get(f"/api/clients/{client_id}/policies")
        assert policies.status_code == 200
        assert policies.json()[0]["days_left"] == 377
        history = client.get(f"/api/clients/{client_id}/history")
        assert history.status_code == 200
        assert history.json()[0]["to_status"] == "draft"
    finally:
        api.app.dependency_overrides.clear()


def test_the_client_card_has_both_blocks_and_script():
    page = (WEB / "templates" / "clients.html").read_text(encoding="utf-8")
    assert 'id="client-policies-list"' in page
    assert 'id="client-history-list"' in page
    assert "/client-workspace.js" in page


def test_workspace_script_renders_text_not_html():
    script = (WEB / "static" / "client-workspace.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script
    assert "textContent" in script
    assert "/api/clients/" in script and "/policies" in script and "/history" in script
    assert "request-policies-changed" in script
