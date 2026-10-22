from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from auto_insurer.models import IssuedPolicy
from auto_insurer.schemas import IssuedPolicyCreate


def test_issued_policy_has_durable_links_and_effective_dates():
    assert IssuedPolicy.__tablename__ == "issued_policies"
    assert {"request_id", "client_id", "vehicle_id", "quote_id", "start_date", "end_date"}.issubset(
        IssuedPolicy.__table__.columns.keys()
    )
    foreign_keys = {
        fk.parent.name: fk.ondelete for fk in IssuedPolicy.__table__.foreign_keys
    }
    assert foreign_keys["request_id"] == "SET NULL"
    assert foreign_keys["client_id"] == "RESTRICT"
    assert foreign_keys["vehicle_id"] == "SET NULL"
    assert foreign_keys["quote_id"] == "SET NULL"


def test_issued_policy_schema_normalizes_required_values():
    policy = IssuedPolicyCreate(
        insurer_name="  Example Insurer  ",
        policy_number="  POL-123  ",
        premium_amount=Decimal("12345.67"),
        issued_at=date(2026, 10, 22),
        start_date=date(2026, 11, 1),
        end_date=date(2027, 10, 31),
    )
    assert policy.insurer_name == "Example Insurer"
    assert policy.policy_number == "POL-123"
    assert policy.currency == "RUB"
    assert policy.status == "issued"
    assert policy.payment_status == "unpaid"


def test_issued_policy_rejects_inverted_effective_dates():
    with pytest.raises(ValidationError):
        IssuedPolicyCreate(
            insurer_name="Example Insurer",
            policy_number="POL-123",
            premium_amount=Decimal(1000),
            issued_at=date(2026, 10, 22),
            start_date=date(2027, 1, 1),
            end_date=date(2026, 12, 31),
        )


def test_issued_policy_routes_are_registered():
    from auto_insurer.api import app

    paths = set(app.openapi()["paths"])
    assert "/api/requests/{request_id}/policies" in paths


def test_request_policy_ui_lists_and_creates_policy_records():
    from pathlib import Path

    source = (Path(__file__).resolve().parents[1] / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "ensureRequestPoliciesSection();" in source
    assert "'/api/requests/' + currentRequest.id + '/policies'" in source
    assert "'/api/requests/' + requestId + '/policies'" in source
