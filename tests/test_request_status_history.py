import os
import subprocess
import sys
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


def test_migration_chain_renders_offline_sql():
    # Offline mode needs no database; it proves the revision chain and the new DDL are valid.
    # Keep the system PATH: an empty one breaks winsock provider init on Windows.
    # Offline mode never touches the database, so the dummy DATABASE_URL stays unreachable.
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0027_stale_calc_marker:head", "--sql"],
        capture_output=True, text=True, timeout=120, check=False,
        encoding="utf-8", errors="replace",
        env={"AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db", "PATH": os.environ.get("PATH", ""),
             "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""), "PYTHONIOENCODING": "utf-8"},
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert "CREATE TABLE request_status_history" in result.stdout
    assert "ADD COLUMN sent_to_client_at" in result.stdout
