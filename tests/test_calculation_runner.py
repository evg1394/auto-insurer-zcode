"""Runner: success, connector failure, switched-off, reuse within 15 minutes, API mapping, SQL."""
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.dialects import postgresql

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import CalculationAttempt
from auto_insurer.services import calculation_runner as runner
from auto_insurer.services.connectors import CONNECTORS, ConnectorError
from auto_insurer.services.integrations import Credentials

NOW = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)


def _attempt(status="pending", **extra):
    base = {
        "id": uuid4(), "request_id": uuid4(), "snapshot_id": uuid4(), "sequence": 1,
        "provider_code": "demo_insurer", "provider_type": "insurer", "status": status,
        "request_snapshot_json": {"k": 1}, "result_metadata_json": None, "error_code": None,
        "error_message": None, "started_at": NOW, "finished_at": None,
    }
    base.update(extra)
    return SimpleNamespace(**base)


class FakeSession:
    def __init__(self, attempt=None):
        self.objects = {}
        if attempt:
            self.objects[attempt.id] = attempt
        self.request = SimpleNamespace(id=uuid4())

    def get(self, model, key):
        return self.request if key == self.request.id else self.objects.get(key)

    def commit(self):
        pass


@pytest.fixture
def env(monkeypatch):
    state = SimpleNamespace(calls=0, quotes=[], created=[], recent=None, snapshot=uuid4())
    session = FakeSession()

    def fake_create_attempt(sess, request_id, data):
        attempt = _attempt(request_id=request_id, provider_code=data.provider_code)
        sess.objects[attempt.id] = attempt
        state.created.append(attempt)
        return runner.CalculationAttemptRead.model_validate(attempt)

    def fake_create_quote(sess, request_id, attempt_id, offer):
        state.quotes.append(offer)

    monkeypatch.setattr(runner, "create_calculation_attempt", fake_create_attempt)
    monkeypatch.setattr(runner, "create_quote", fake_create_quote)
    monkeypatch.setattr(runner, "_latest_snapshot_id", lambda s, r: state.snapshot)
    monkeypatch.setattr(runner, "_recent_completed_attempt", lambda *a: state.recent)
    monkeypatch.setattr(runner, "_attempt_quotes", lambda s, a: list(state.quotes))
    monkeypatch.setattr(
        runner, "resolve_credentials", lambda s, p: Credentials(True, None, needs_secret=False)
    )
    return SimpleNamespace(session=session, state=state, monkeypatch=monkeypatch)


def test_success_stores_offers(env):
    result = runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    assert result["reused"] is False and len(env.state.quotes) == 2


def test_connector_error_marks_attempt_failed_without_raising(env):
    class Broken:
        info = CONNECTORS["demo_insurer"].info

        def calculate(self, snapshot, credentials):
            raise ConnectorError("timeout", "Сервис не ответил вовремя.")

    env.monkeypatch.setattr(runner, "get_connector", lambda code: Broken())
    result = runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    attempt = env.state.created[0]
    assert attempt.status == "failed" and attempt.error_code == "timeout"
    assert result["attempt"].status == "failed" and env.state.quotes == []


def test_unexpected_bug_is_contained_and_not_leaked(env, caplog):
    class Bug:
        info = CONNECTORS["demo_insurer"].info

        def calculate(self, snapshot, credentials):
            raise KeyError("secret-token-123")

    env.monkeypatch.setattr(runner, "get_connector", lambda code: Bug())
    runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    attempt = env.state.created[0]
    assert attempt.error_code == "internal" and "secret-token" not in attempt.error_message
    assert "secret-token" not in caplog.text


def test_empty_result_is_a_failed_attempt(env):
    class Empty:
        info = CONNECTORS["demo_insurer"].info

        def calculate(self, snapshot, credentials):
            return []

    env.monkeypatch.setattr(runner, "get_connector", lambda code: Empty())
    runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    assert env.state.created[0].error_code == "no_offers"


def test_switched_off_connector_is_refused_before_any_attempt(env):
    env.monkeypatch.setattr(runner, "resolve_credentials", lambda s, p: Credentials(False, None, False))
    with pytest.raises(runner.ConnectorUnavailable):
        runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    assert env.state.created == []


def test_unknown_connector_and_missing_request(env):
    with pytest.raises(runner.ConnectorNotFound):
        runner.run_connector_calculation(env.session, env.session.request.id, "nope", NOW)
    assert runner.run_connector_calculation(env.session, uuid4(), "demo_insurer", NOW) is None


def test_recent_completed_attempt_is_reused_without_calling_connector(env):
    recent = _attempt("completed", finished_at=NOW - timedelta(minutes=3))
    env.state.recent = recent

    class MustNotRun:
        info = CONNECTORS["demo_insurer"].info

        def calculate(self, snapshot, credentials):
            raise AssertionError("connector must not be called for a reused result")

    env.monkeypatch.setattr(runner, "get_connector", lambda code: MustNotRun())
    result = runner.run_connector_calculation(env.session, env.session.request.id, "demo_insurer", NOW)
    assert result["reused"] is True and env.state.created == []


def test_reuse_and_snapshot_queries_compile_for_postgresql():
    from sqlalchemy import select

    from auto_insurer.models import RequestDataSnapshot

    class Capture:
        def __init__(self):
            self.sql = []

        def scalar(self, statement):
            self.sql.append(str(statement.compile(dialect=postgresql.dialect())))

    cap = Capture()
    runner._latest_snapshot_id(cap, uuid4())
    runner._recent_completed_attempt(cap, uuid4(), "demo_insurer", uuid4(), NOW)
    assert "request_data_snapshots" in cap.sql[0] and "calculation_attempts" in cap.sql[1]
    assert "finished_at >=" in cap.sql[1]
    assert select(CalculationAttempt) is not None and RequestDataSnapshot is not None


def test_api_maps_errors(monkeypatch):
    api.app.dependency_overrides[get_session] = lambda: object()
    client = TestClient(api.app)
    rid = uuid4()
    try:
        for exc, code in (
            (runner.ConnectorNotFound("x"), 404),
            (runner.ConnectorUnavailable("off"), 409),
            (ValueError("no snapshot"), 409),
        ):
            def boom(*a, _e=exc, **k):
                raise _e

            monkeypatch.setattr(api, "run_connector_calculation", boom)
            response = client.post(f"/api/requests/{rid}/calculations/run", json={"provider_code": "x"})
            assert response.status_code == code
        monkeypatch.setattr(api, "run_connector_calculation", lambda *a, **k: None)
        assert client.post(f"/api/requests/{rid}/calculations/run", json={"provider_code": "x"}).status_code == 404
    finally:
        api.app.dependency_overrides.clear()
