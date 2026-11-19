from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from auto_insurer.models import InsuranceQuote
from auto_insurer.services import calculations
from auto_insurer.services.calculations import QuoteStateError, mark_quote_sent


class FakeSession:
    def __init__(self, quote, request):
        self.quote, self.request, self.added, self.commits = quote, request, [], 0

    def scalar(self, _statement):
        return self.quote

    def get(self, _model, _id):
        return self.request

    def add(self, obj):
        self.added.append(obj)

    def commit(self):
        self.commits += 1

    def refresh(self, _obj):
        pass


FOLLOW_UPS = []


@pytest.fixture(autouse=True)
def _follow_up_recorder(monkeypatch):
    FOLLOW_UPS.clear()
    monkeypatch.setattr(
        calculations, "safe_ensure_follow_up_task", lambda session, request: FOLLOW_UPS.append(request)
    )


@pytest.fixture(autouse=True)
def _plain_read(monkeypatch):
    # The real read schema needs every column; only the fields under test matter here.
    monkeypatch.setattr(
        calculations.InsuranceQuoteRead, "model_validate", staticmethod(lambda quote: quote)
    )


def _quote(status="offered", sent=None):
    return SimpleNamespace(status=status, sent_to_client_at=sent)


def _request(status):
    return SimpleNamespace(
        id="r1", status=status, client_id="c1", title="ОСАГО — Иванов"
    )


def test_column_exists_and_is_nullable():
    assert InsuranceQuote.__table__.columns["sent_to_client_at"].nullable is True


def test_sending_records_time_and_moves_request_to_awaiting_payment():
    quote, request = _quote(), _request("calculating")
    session = FakeSession(quote, request)
    mark_quote_sent(session, "r1", "q1", True)
    assert isinstance(quote.sent_to_client_at, datetime) and quote.sent_to_client_at.tzinfo == UTC
    assert request.status == "awaiting_payment"
    assert session.added[0].source == "quote_sent" and session.commits == 1


def test_sending_never_regresses_a_later_stage():
    for later in ("awaiting_payment", "issued", "refused", "cancelled"):
        request = _request(later)
        mark_quote_sent(FakeSession(_quote(), request), "r1", "q1", True)
        assert request.status == later


def test_rejected_or_expired_quote_cannot_be_sent():
    for status in ("rejected", "expired"):
        with pytest.raises(QuoteStateError):
            mark_quote_sent(FakeSession(_quote(status), _request("calculating")), "r1", "q1", True)


def test_sending_twice_keeps_the_first_timestamp():
    first = datetime(2026, 11, 1, tzinfo=UTC)
    quote = _quote(sent=first)
    mark_quote_sent(FakeSession(quote, _request("calculating")), "r1", "q1", True)
    assert quote.sent_to_client_at == first


def test_undo_clears_the_fact_without_changing_request_status():
    quote, request = _quote(sent=datetime.now(UTC)), _request("awaiting_payment")
    mark_quote_sent(FakeSession(quote, request), "r1", "q1", False)
    assert quote.sent_to_client_at is None and request.status == "awaiting_payment"


def test_unknown_quote_returns_none():
    assert mark_quote_sent(FakeSession(None, _request("draft")), "r1", "q1", True) is None


def test_route_is_registered():
    from auto_insurer.api import app

    assert "/api/requests/{request_id}/quotes/{quote_id}/sent" in app.openapi()["paths"]


def test_quote_row_shows_sent_button_only_for_active_quotes():
    import json
    import shutil
    import subprocess
    from pathlib import Path

    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    root = Path(__file__).resolve().parents[1]
    completed = subprocess.run(
        [node, str(root / "tests/js/render_quote_check.js"),
         str(root / "src/auto_insurer/web/static/request-ui.js")],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["offeredNotSent"]["sentButton"] == "true"
    assert result["offeredNotSent"]["hasSentText"] is False
    assert result["offeredSent"]["sentButton"] == "false"
    assert result["offeredSent"]["hasSentText"] is True
    assert result["selectedNotSent"]["sentButton"] == "true"
    assert result["rejected"]["sentButton"] is None


def test_request_form_keeps_stage_in_sync_after_marking_sent():
    from pathlib import Path

    script = (Path(__file__).resolve().parents[1] / "src/auto_insurer/web/static/request-ui.js").read_text(
        encoding="utf-8"
    )
    assert "/sent'" in script
    assert "currentRequest.status = fresh.status" in script


def test_follow_up_task_only_on_first_send_never_on_repeat_or_undo():
    quote, request = _quote(), _request("quoted")
    session = FakeSession(quote, request)
    mark_quote_sent(session, "r1", "q1", True)
    assert FOLLOW_UPS == [request]
    mark_quote_sent(session, "r1", "q1", True)  # already sent: no second task
    assert FOLLOW_UPS == [request]
    mark_quote_sent(session, "r1", "q1", False)
    assert FOLLOW_UPS == [request]
