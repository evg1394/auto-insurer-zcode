"""Selecting a quote archives competitors by flag, not by matching refusal text."""
from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from auto_insurer.db import Base
from auto_insurer.models import (
    CalculationAttempt,
    Client,
    InsuranceQuote,
    InsuranceRequest,
)
from auto_insurer.schemas import InsuranceQuoteStatusUpdate
from auto_insurer.services.calculations import update_quote_status

AUTO_TEXT = "Другое предложение выбрано"


def _quote(request_id, attempt_id, insurer, status="offered", reason=None):
    return InsuranceQuote(
        id=uuid4(),
        request_id=request_id,
        calculation_attempt_id=attempt_id,
        insurer_name=insurer,
        premium_amount=Decimal(1000),
        status=status,
        refusal_reason=reason,
        auto_rejected=False,
    )


def test_only_auto_rejected_quotes_are_restored_after_undo(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'quotes.db'}")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        client = Client(id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван")
        session.add(client)
        session.flush()
        request = InsuranceRequest(
            id=uuid4(), client_id=client.id, insurance_type="osago", status="calculating",
            title="ОСАГО — Иванов", start_date=date(2026, 11, 20), end_date=date(2027, 11, 19),
        )
        session.add(request)
        session.flush()
        attempt = CalculationAttempt(
            id=uuid4(), request_id=request.id, sequence=1, provider_code="manual",
            provider_type="manual", status="pending", request_snapshot_json={},
        )
        session.add(attempt)
        session.flush()
        first = _quote(request.id, attempt.id, "Первая")
        second = _quote(request.id, attempt.id, "Вторая")
        manual = _quote(request.id, attempt.id, "Ручная", status="rejected", reason=AUTO_TEXT)
        session.add_all([first, second, manual])
        session.commit()

        update_quote_status(
            session, request.id, first.id, InsuranceQuoteStatusUpdate(status="selected")
        )
        session.refresh(second)
        session.refresh(manual)
        assert second.status == "rejected" and second.auto_rejected is True
        assert manual.status == "rejected" and manual.auto_rejected is False

        update_quote_status(
            session, request.id, first.id, InsuranceQuoteStatusUpdate(status="offered")
        )
        session.refresh(second)
        session.refresh(manual)
        assert second.status == "offered" and second.auto_rejected is False
        assert manual.status == "rejected" and manual.auto_rejected is False
    engine.dispose()


def test_insurance_quote_has_explicit_auto_rejected_column():
    assert "auto_rejected" in InsuranceQuote.__table__.columns
