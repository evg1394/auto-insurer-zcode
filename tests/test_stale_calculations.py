from datetime import UTC, date, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

from auto_insurer.services.stale_calculations import cleanup_stale_calculations


def _session(request, policies, attempts):
    session = MagicMock()
    session.scalars.side_effect = [
        SimpleNamespace(all=lambda: [request]),
        SimpleNamespace(all=lambda: policies),
        SimpleNamespace(all=lambda: attempts),
    ]
    return session


def test_future_policy_preserves_calculations_and_quotes():
    request = SimpleNamespace(id=uuid4(), start_date=date(2026, 1, 1), needs_fresh_calculation=False)
    future_policy = SimpleNamespace(start_date=date(2026, 12, 1))
    session = _session(request, [future_policy], [])

    result = cleanup_stale_calculations(session, today=date(2026, 10, 22))

    assert result == {"deleted_attempts": 0, "marked_for_recalculation": 0}
    assert session.scalars.call_count == 2
    session.delete.assert_not_called()
    session.commit.assert_not_called()


def test_future_policy_preserves_history_when_another_policy_has_started():
    request = SimpleNamespace(id=uuid4(), start_date=date(2026, 1, 1), needs_fresh_calculation=False)
    policies = [
        SimpleNamespace(start_date=date(2026, 10, 1)),
        SimpleNamespace(start_date=date(2026, 12, 1)),
    ]
    attempt = SimpleNamespace(started_at=datetime(2026, 9, 20, tzinfo=UTC))
    session = _session(request, policies, [attempt])

    result = cleanup_stale_calculations(session, today=date(2026, 10, 22))

    assert result == {"deleted_attempts": 0, "marked_for_recalculation": 0}
    assert session.scalars.call_count == 2
    session.delete.assert_not_called()
    session.commit.assert_not_called()


def test_effective_policy_date_removes_pre_effective_attempts():
    request = SimpleNamespace(id=uuid4(), start_date=date(2026, 1, 1), needs_fresh_calculation=False)
    policy = SimpleNamespace(start_date=date(2026, 10, 1))
    attempt = SimpleNamespace(started_at=datetime(2026, 9, 20, tzinfo=UTC))
    session = _session(request, [policy], [attempt])

    result = cleanup_stale_calculations(session, today=date(2026, 10, 22))

    assert result == {"deleted_attempts": 1, "marked_for_recalculation": 0}
    session.delete.assert_called_once_with(attempt)
    assert request.needs_fresh_calculation is False
    session.commit.assert_called_once()


def test_elapsed_request_without_policy_prompts_for_fresh_calculation():
    request = SimpleNamespace(id=uuid4(), start_date=date(2026, 10, 1), needs_fresh_calculation=False)
    attempt = SimpleNamespace(started_at=datetime(2026, 9, 20, tzinfo=UTC))
    session = _session(request, [], [attempt])

    result = cleanup_stale_calculations(session, today=date(2026, 10, 22))

    assert result == {"deleted_attempts": 1, "marked_for_recalculation": 1}
    assert request.needs_fresh_calculation is True
    session.delete.assert_called_once_with(attempt)
