"""Commission (КВ) on issued policies: schema, service mapping, UI field."""
import pathlib
from datetime import date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from auto_insurer.schemas import ClientPolicyRead, IssuedPolicyCreate, IssuedPolicyRead
from auto_insurer.services.client_card import list_client_policies

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _payload(**overrides):
    data = {
        "insurer_name": "Росгосстрах",
        "premium_amount": "8450.50",
        "commission_amount": "1690.10",
        "issued_at": "2026-11-20",
        "start_date": "2026-12-01",
        "end_date": "2027-11-30",
    }
    data.update(overrides)
    return data


def test_policy_create_accepts_commission_and_rejects_negative():
    policy = IssuedPolicyCreate(**_payload())
    assert policy.commission_amount == Decimal("1690.10")
    assert IssuedPolicyCreate(**_payload(commission_amount=None)).commission_amount is None
    with pytest.raises(ValidationError):
        IssuedPolicyCreate(**_payload(commission_amount="-1"))


def test_policy_read_has_commission_field():
    assert "commission_amount" in IssuedPolicyRead.model_fields
    assert "commission_amount" in ClientPolicyRead.model_fields


class _All:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, policies=()):
        self.policies = policies

    def get(self, model, key):
        return object()

    def scalars(self, statement):
        return _All(self.policies)


def test_client_card_policy_carries_the_commission():
    policy = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), client_id=uuid4(), vehicle_id=None, quote_id=None,
        insurer_name="Росгосстрах", product_name="ОСАГО", policy_number="XXX 1",
        status="issued", payment_status="paid", premium_amount=Decimal("8450.50"),
        commission_amount=Decimal("1690.10"), currency="RUB",
        issued_at=date(2026, 11, 20), start_date=date(2026, 12, 1),
        end_date=date(2027, 11, 30), notes=None,
        created_at=datetime(2026, 11, 20), updated_at=datetime(2026, 11, 20),
    )
    result = list_client_policies(FakeSession([policy]), uuid4(), today=date(2026, 11, 17))
    assert result[0].commission_amount == Decimal("1690.10")


def test_policy_form_has_the_commission_input():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert 'name="commission_amount"' in script
    assert "commission_amount: String(data.get('commission_amount')" in script
    assert "commission_amount: String(form.elements.commission_amount" in script
    workspace = (ROOT / "src/auto_insurer/web/static/client-workspace.js").read_text(
        encoding="utf-8"
    )
    assert "client-policy-commission" in workspace
