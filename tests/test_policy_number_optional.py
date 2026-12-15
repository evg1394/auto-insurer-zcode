"""Policy number is optional until payment; it can be added later; the form fills from the offer."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from auto_insurer.models import IssuedPolicy
from auto_insurer.schemas import IssuedPolicyCreate, IssuedPolicyUpdate
from auto_insurer.services import issued_policies as service

ROOT = Path(__file__).resolve().parents[1]
JS = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")


def _create(**extra):
    base = {
        "insurer_name": "Ингосстрах", "premium_amount": Decimal(9000),
        "issued_at": date(2026, 11, 13), "start_date": date(2026, 12, 1), "end_date": date(2027, 11, 30),
    }
    base.update(extra)
    return IssuedPolicyCreate(**base)


def test_unpaid_policy_may_have_no_number():
    assert _create().policy_number is None
    assert _create(policy_number="   ").policy_number is None


@pytest.mark.parametrize("payment", ["partial", "paid", "refunded"])
def test_number_is_required_once_payment_started(payment):
    with pytest.raises(ValidationError):
        _create(payment_status=payment)
    assert _create(payment_status=payment, policy_number="ХХХ 1").policy_number == "ХХХ 1"


def test_insurer_is_still_required():
    with pytest.raises(ValidationError):
        _create(insurer_name="  ")


def test_database_column_is_nullable_and_migration_matches():
    assert IssuedPolicy.__table__.c.policy_number.nullable is True
    sql = _offline_sql()
    assert "ALTER COLUMN policy_number DROP NOT NULL" in sql


def _offline_sql() -> str:
    import os
    import subprocess
    import sys

    out = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0030_integration_settings:head", "--sql"],
        capture_output=True, text=True, check=False, cwd=ROOT,
        encoding="utf-8", errors="replace",
        env={
            "AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONIOENCODING": "utf-8",
        },
    )
    assert out.returncode == 0, out.stderr
    return out.stdout


class FakeSession:
    def __init__(self, policy, fail_commit=False):
        self.policy, self.fail_commit, self.rolled_back = policy, fail_commit, False
        self.request = SimpleNamespace(id=uuid4(), status="quoted", needs_fresh_calculation=True)

    def scalar(self, statement):
        return self.policy

    def get(self, model, key):
        return self.request

    def add(self, obj):
        pass

    def commit(self):
        if self.fail_commit:
            raise IntegrityError("x", {}, Exception("dup"))

    def rollback(self):
        self.rolled_back = True

    def refresh(self, obj):
        pass


@pytest.fixture(autouse=True)
def _plain_read(monkeypatch):
    monkeypatch.setattr(service.IssuedPolicyRead, "model_validate", staticmethod(lambda p: p))
    monkeypatch.setattr(service, "change_request_status", lambda *a, **k: True)
    monkeypatch.setattr(service, "_sync_renewal_task", lambda *a, **k: None)


def _policy(**extra):
    base = {"policy_number": None, "payment_status": "unpaid", "status": "issued", "notes": None}
    base.update(extra)
    return SimpleNamespace(**base)


def test_number_and_payment_can_be_added_later():
    policy = _policy()
    session = FakeSession(policy)
    service.update_issued_policy(
        session, uuid4(), uuid4(), IssuedPolicyUpdate(policy_number=" АБВ 77 ", payment_status="paid")
    )
    assert policy.policy_number == "АБВ 77" and policy.payment_status == "paid"


def test_cannot_mark_paid_without_a_number():
    session = FakeSession(_policy())
    with pytest.raises(ValueError, match="номер"):
        service.update_issued_policy(session, uuid4(), uuid4(), IssuedPolicyUpdate(payment_status="paid"))
    assert session.rolled_back is True


def test_update_unknown_policy_returns_none():
    assert service.update_issued_policy(FakeSession(None), uuid4(), uuid4(), IssuedPolicyUpdate()) is None


def test_duplicate_number_gives_readable_error():
    session = FakeSession(_policy(), fail_commit=True)
    with pytest.raises(ValueError, match="уже записан"):
        service.update_issued_policy(session, uuid4(), uuid4(), IssuedPolicyUpdate(policy_number="1"))
    assert session.rolled_back is True


def test_form_number_not_required_and_edit_route_used():
    assert 'name="policy_number" maxlength="100" required' not in JS
    assert "/policies/' + editId" in JS and "data-edit-policy" in JS


def test_form_fills_from_offer_and_preselects_selected_one():
    assert "fillFromQuote(" in JS
    assert "q.status === 'selected'" in JS
    for field in ("insurer_name", "product_name", "premium_amount"):
        assert f"form.elements.{field}.value = quote." in JS


def test_policy_update_route_registered():
    from auto_insurer.api import app

    assert "put" in app.openapi()["paths"]["/api/requests/{request_id}/policies/{policy_id}"]


def test_policy_update_endpoint_runs_and_maps_errors(monkeypatch):
    from fastapi.testclient import TestClient

    from auto_insurer import api
    from auto_insurer.db import get_session

    api.app.dependency_overrides[get_session] = lambda: object()
    url = f"/api/requests/{uuid4()}/policies/{uuid4()}"
    client = TestClient(api.app)
    try:
        monkeypatch.setattr(api, "update_issued_policy", lambda *a: None)
        assert client.put(url, json={"policy_number": "1"}).status_code == 404

        def refuse(*args):
            raise ValueError("Укажите номер полиса")

        monkeypatch.setattr(api, "update_issued_policy", refuse)
        assert client.put(url, json={"payment_status": "paid"}).status_code == 400
        assert client.put(url, json={"payment_status": "bogus"}).status_code == 422
    finally:
        api.app.dependency_overrides.clear()
