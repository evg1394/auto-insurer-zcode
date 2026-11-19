"""Back-fill of renewal tasks for policies recorded before automation existed."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.services import automation

TODAY = date(2026, 11, 13)
SRC = Path(__file__).resolve().parents[1] / "src/auto_insurer"


class FakeSession:
    def __init__(self, rows, seen_before=None):
        self.rows, self.seen_before, self.added = rows, seen_before, []

    def execute(self, statement):
        return SimpleNamespace(all=lambda: self.rows)

    def scalar(self, statement):
        return self.seen_before

    def scalars(self, statement):
        return SimpleNamespace(all=list)

    def add(self, obj):
        self.added.append(obj)


def _row():
    policy = SimpleNamespace(
        id=uuid4(), insurer_name="Демо", policy_number=None, status="issued",
        end_date=date(2027, 3, 1),
    )
    request = SimpleNamespace(id=uuid4(), client_id=uuid4())
    return policy, request


def test_creates_a_task_for_each_policy_without_one():
    session = FakeSession([_row(), _row()])
    assert automation.backfill_renewal_tasks(session, TODAY) == 2
    assert all(t.task_type == "renewal" and "до 01.03.2027" in t.title for t in session.added)


def test_never_recreates_a_task_that_already_existed_in_any_status():
    session = FakeSession([_row()], seen_before=uuid4())
    assert automation.backfill_renewal_tasks(session, TODAY) == 0 and session.added == []


def test_route_is_gated_by_the_switch_and_button_exists():
    api = (SRC / "api.py").read_text(encoding="utf-8")
    assert '"/api/automation/renewal-backfill"' in api and '"auto_renewal_task"' in api
    script = (SRC / "web/static/integrations.js").read_text(encoding="utf-8")
    assert "/api/automation/renewal-backfill" in script
