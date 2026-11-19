"""Automatic renewal task: dates, idempotency, no task for ended/cancelled policies, safe failure."""
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.exc import OperationalError

from auto_insurer.services import automation

TODAY = date(2026, 11, 12)


class FakeSession:
    def __init__(self, existing=None, fail=False):
        self.existing, self.fail, self.added, self.rolled_back = existing, fail, [], False
        self.settings = {}

    def scalar(self, statement):
        return self.existing

    def add(self, obj):
        self.added.append(obj)

    @contextmanager
    def begin_nested(self):
        try:
            yield
        except Exception:
            self.rolled_back = True
            raise

    def get(self, model, key):
        return self.settings.get(key)


def _policy(end=date(2027, 3, 1), status="issued"):
    return SimpleNamespace(
        id=uuid4(), insurer_name="Демо", policy_number="123", status=status, end_date=end
    )


REQUEST = SimpleNamespace(id=uuid4(), client_id=uuid4())


def test_dates_30_days_before_end_with_two_week_window():
    assert automation.renewal_task_dates(date(2027, 3, 1), TODAY) == (date(2026, 12, 17), date(2026, 12, 31))


def test_dates_never_in_the_past_and_none_for_ended_policy():
    assert automation.renewal_task_dates(date(2026, 11, 20), TODAY) == (TODAY, TODAY)
    assert automation.renewal_task_dates(date(2026, 11, 11), TODAY) is None


def test_creates_linked_untyped_free_renewal_task():
    session = FakeSession()
    policy = _policy()
    task = automation.ensure_renewal_task(session, REQUEST, policy, TODAY)
    assert session.added == [task]
    assert task.task_type == "renewal" and task.request_id == REQUEST.id
    assert task.client_id == REQUEST.client_id and task.recurrence == "none"
    assert task.policy_id == policy.id
    assert task.due_date == date(2026, 12, 31) and "до 01.03.2027" in task.title and "№" not in task.title


def test_second_call_does_not_duplicate():
    session = FakeSession(existing=uuid4())
    assert automation.ensure_renewal_task(session, REQUEST, _policy(), TODAY) is None
    assert session.added == []


def test_cancelled_or_ended_policy_gets_no_task():
    session = FakeSession()
    assert automation.ensure_renewal_task(session, REQUEST, _policy(status="cancelled"), TODAY) is None
    assert automation.ensure_renewal_task(session, REQUEST, _policy(end=date(2026, 1, 1)), TODAY) is None
    assert session.added == []


def test_database_failure_is_contained(monkeypatch):
    session = FakeSession()

    def boom(*args, **kwargs):
        raise OperationalError("insert", {}, Exception("secret detail"))

    monkeypatch.setattr(automation, "ensure_renewal_task", boom)
    automation.safe_ensure_renewal_task(session, REQUEST, _policy(), TODAY)
    assert session.rolled_back is True


def test_policy_service_calls_automation_before_commit():
    source = (Path(automation.__file__).parent / "issued_policies.py").read_text(encoding="utf-8")
    assert source.index("safe_ensure_renewal_task(session, request, policy)") < source.index(
        "session.commit()", source.index("session.add(policy)")
    )


def test_follow_up_task_is_due_in_two_days_and_idempotent():
    session = FakeSession()
    task = automation.ensure_follow_up_task(session, REQUEST, TODAY)
    assert task.task_type == "follow_up" and task.due_date == date(2026, 11, 14)
    assert task.request_id == REQUEST.id and task.client_id == REQUEST.client_id
    assert automation.ensure_follow_up_task(FakeSession(existing=uuid4()), REQUEST, TODAY) is None


def test_follow_up_failure_is_contained(monkeypatch):
    def boom(*args, **kwargs):
        raise OperationalError("insert", {}, Exception("x"))

    monkeypatch.setattr(automation, "ensure_follow_up_task", boom)
    session = FakeSession()
    automation.safe_ensure_follow_up_task(session, REQUEST, TODAY)
    assert session.rolled_back is True


def test_automation_can_be_switched_off_in_settings():
    for code, call in (
        ("auto_renewal_task", lambda s: automation.safe_ensure_renewal_task(s, REQUEST, _policy(), TODAY)),
        ("auto_follow_up_task", lambda s: automation.safe_ensure_follow_up_task(s, REQUEST, TODAY)),
    ):
        session = FakeSession()
        session.settings[code] = SimpleNamespace(provider=code, enabled=False, secret_encrypted=None)
        call(session)
        assert session.added == [], code


def test_automation_is_on_by_default():
    from auto_insurer.services.integrations import resolve_credentials

    for code in ("auto_renewal_task", "auto_follow_up_task"):
        assert resolve_credentials(FakeSession(), code).available is True
