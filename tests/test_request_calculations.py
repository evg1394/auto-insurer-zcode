from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from auto_insurer.models import CalculationAttempt, InsuranceQuote
from auto_insurer.schemas import (
    CalculationAttemptCreate,
    CalculationAttemptRead,
    InsuranceQuoteCreate,
    InsuranceQuoteRead,
    InsuranceQuoteStatusUpdate,
)

ROOT = Path(__file__).resolve().parents[1]


def test_calculation_attempt_model_captures_provider_and_snapshot():
    table = CalculationAttempt.__table__
    assert table.name == "calculation_attempts"
    assert {
        "id", "request_id", "snapshot_id", "sequence", "provider_code", "provider_type",
        "status", "request_snapshot_json", "result_metadata_json", "error_code", "error_message",
    } <= set(table.columns.keys())
    assert any(
        constraint.name == "uq_calculation_attempts_request_sequence"
        for constraint in table.constraints
    )


def test_quote_model_keeps_amount_and_decision_separate():
    table = InsuranceQuote.__table__
    assert table.name == "insurance_quotes"
    assert {
        "request_id", "calculation_attempt_id", "insurer_name", "premium_amount", "currency",
        "status", "valid_until", "details_json", "refusal_reason",
    } <= set(table.columns.keys())
    assert str(table.c.premium_amount.type) == "NUMERIC(12, 2)"


def test_calculation_attempt_provider_is_normalized():
    data = CalculationAttemptCreate(provider_code="  Manual  ")
    assert data.provider_code == "manual"
    assert data.provider_type == "manual"


def test_quote_schema_requires_positive_rub_premium():
    quote = InsuranceQuoteCreate(insurer_name=" Insurer ", premium_amount=Decimal("1234.50"))
    assert quote.insurer_name == "Insurer"
    assert quote.currency == "RUB"
    with pytest.raises(ValidationError):
        InsuranceQuoteCreate(insurer_name="Insurer", premium_amount=Decimal(0))
    with pytest.raises(ValidationError):
        InsuranceQuoteCreate(
            insurer_name="Insurer", premium_amount=Decimal(100), currency="USD"
        )


def test_rejection_requires_a_reason():
    with pytest.raises(ValidationError):
        InsuranceQuoteStatusUpdate(status="rejected")
    assert InsuranceQuoteStatusUpdate(
        status="rejected", refusal_reason="  \u041d\u0435 \u043f\u043e\u0434\u0445\u043e\u0434\u0438\u0442 \u043a\u043b\u0438\u0435\u043d\u0442\u0443  "
    ).refusal_reason == "\u041d\u0435 \u043f\u043e\u0434\u0445\u043e\u0434\u0438\u0442 \u043a\u043b\u0438\u0435\u043d\u0442\u0443"


def test_calculation_and_quote_api_routes_exist():
    api = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    assert '"/api/requests/{request_id}/calculations"' in api
    assert '"/api/requests/{request_id}/quotes"' in api
    assert '"/api/requests/{request_id}/calculations/{attempt_id}/quotes"' in api
    assert '"/api/requests/{request_id}/quotes/{quote_id}"' in api

def test_read_schemas_accept_orm_attributes():
    assert CalculationAttemptRead.model_config["from_attributes"] is True
    assert InsuranceQuoteRead.model_config["from_attributes"] is True

def test_calculation_statuses_are_localized_in_request_ui():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "pending: 'Ожидает выполнения'" in script
    assert "completed: 'Завершён'" in script
    assert "failed: 'Ошибка'" in script
    assert "calculationStatusLabels[attempt.status] || attempt.status" in script


def test_client_request_list_shows_calculation_and_quote_summary():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "fetch('/api/requests/' + request.id + '/calculations')" in script
    assert "fetch('/api/requests/' + request.id + '/quotes')" in script
    assert r"\u0420\u0430\u0441\u0447\u0451\u0442: " in script
    assert r"\u041f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0439: " in script
    assert "????" not in script
    assert r"\u0412\u044b\u0431\u0440\u0430\u043d\u043e \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0435" in script


def test_calculation_service_has_monotonic_request_status_transitions():
    service = (ROOT / "src/auto_insurer/services/calculations.py").read_text(encoding="utf-8")
    assert 'REQUEST_CALCULATION_START_STATUSES = {"draft", "awaiting_documents", "underwriting"}' in service
    assert 'REQUEST_OFFER_READY_STATUSES = {"draft", "awaiting_documents", "underwriting", "calculating"}' in service
    assert '_advance_request_status(session, request, REQUEST_CALCULATION_START_STATUSES, "calculating")' in service
    assert '_advance_request_status(session, request, REQUEST_OFFER_READY_STATUSES, "calculating")' in service


def test_quote_status_can_be_undone_and_competing_offers_are_archived():
    assert InsuranceQuoteStatusUpdate(status="offered").status == "offered"
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    service = (ROOT / "src/auto_insurer/services/calculations.py").read_text(encoding="utf-8")
    assert 'data-quote-action="offered"' in script
    assert "request-history" in script
    assert 'InsuranceQuote.status: "rejected"' in service
    assert 'InsuranceQuote.status: "offered"' in service
