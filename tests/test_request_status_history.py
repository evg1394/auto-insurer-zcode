from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.models import ActivityEvent, RequestStatusHistory
from auto_insurer.services.status_history import change_request_status


class FakeSession:
    def __init__(self):
        self.added = []

    def add(self, obj):
        self.added.append(obj)

    def scalar(self, statement):
        return None

    def execute(self, statement):
        return SimpleNamespace(rowcount=0)

def _request(status="draft"):
    return SimpleNamespace(
        id="req-1", status=status, client_id=uuid4(), title="ОСАГО — Иванов"
    )

def test_status_change_is_logged_with_source():
    session, request = FakeSession(), _request("draft")
    assert change_request_status(session, request, "awaiting_documents", "manual") is True
    assert request.status == "awaiting_documents"
    (row,) = [item for item in session.added if isinstance(item, RequestStatusHistory)]
    assert (row.from_status, row.to_status, row.source) == ("draft", "awaiting_documents", "manual")
    (event,) = [item for item in session.added if isinstance(item, ActivityEvent)]
    assert event.kind == "request.status_changed"
    assert event.payload == {"from": "draft", "to": "awaiting_documents", "source": "manual"}

def test_unchanged_status_writes_nothing():
    session, request = FakeSession(), _request("calculating")
    assert change_request_status(session, request, "calculating", "manual") is False
    assert session.added == [] and request.status == "calculating"

def test_terminal_status_sets_closed_at_once_and_reopening_clears_it():
    from datetime import UTC

    request = _request("draft")
    change_request_status(FakeSession(), request, "issued", "policy")
    first = request.closed_at
    assert first is not None and first.tzinfo == UTC
    # Editing an already-closed request must not shift the close date.
    change_request_status(FakeSession(), request, "cancelled", "manual")
    assert request.closed_at == first
    # Reopening a terminal request clears the close date.
    change_request_status(FakeSession(), request, "awaiting_documents", "manual")
    assert request.closed_at is None

def test_history_route_and_model_are_registered():
    from auto_insurer.api import app

    assert "/api/requests/{request_id}/status-history" in app.openapi()["paths"]
    assert RequestStatusHistory.__tablename__ == "request_status_history"
    fk = next(iter(RequestStatusHistory.__table__.foreign_keys))
    assert fk.ondelete == "CASCADE"

def test_every_status_writer_goes_through_the_history_helper():
    import inspect

    from auto_insurer.services import calculations, issued_policies, requests

    for module in (calculations, issued_policies, requests):
        source = inspect.getsource(module)
        assert "change_request_status" in source
        assert ".status = " not in source.replace("quote.status", "").replace("attempt.status", "").replace(
            "policy.status", ""
        ).replace("task.status", ""), module.__name__

