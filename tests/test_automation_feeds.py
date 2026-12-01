"""Automation feeds for n8n: renewal control and overdue escalation (read-only).

The pure shape tests run on fakes; the SQL filters (statuses, due dates) are proven against a disposable
PostgreSQL schema (skipped unless TEST_DATABASE_URL is set), never against the owner's data.
"""
import json
import os
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from auto_insurer import api
from auto_insurer.db import Base, get_session
from auto_insurer.models import Client, Task
from auto_insurer.services import automation_feeds
from auto_insurer.services.renewals import RenewalRow

DOCS = Path(__file__).resolve().parents[1] / "docs" / "n8n"


class FakeSession:
    """Renewal rows are injected by the tests; the task query returns the records below."""

    def __init__(self, tasks=None):
        self.tasks = tasks or []

    def get(self, model, key):
        return None  # no integration row: the automation token is not set

    def scalars(self, statement):
        if statement.column_descriptions[0]["entity"] is Task:
            return SimpleNamespace(all=lambda: self.tasks)
        return SimpleNamespace(all=list)


def _renewal_row(days_left, *, source="crm", policy_id=None):
    end = date.today() + timedelta(days=days_left)
    return RenewalRow(
        policy_id=policy_id or uuid4(), client_id=uuid4(), client_name="Иванов Иван",
        insurer_name="Демо", product_name="ОСАГО", policy_number="123", vehicle_name="Lada Vesta",
        end_date=end, days_left=days_left, premium_text="8 450,50", commission_text="—",
        premium_amount=Decimal("8450.50"), commission_amount=Decimal(0), request_id=None,
        bucket=14 if days_left <= 14 else 30 if days_left <= 30 else 60, source=source,
    )


def _fake_task(due_days_ago, *, task_type="renewal", status="open", policy_id=None):
    return SimpleNamespace(
        id=uuid4(), client_id=uuid4(), policy_id=policy_id or uuid4(), request_id=None,
        title="Продление полиса Демо",
        client=SimpleNamespace(last_name="Иванов", first_name="Иван", middle_name=None, organization_name=None),
        request=None, status=status, task_type=task_type,
        due_date=date.today() - timedelta(days=due_days_ago),
    )


@pytest.fixture()
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"check_{uuid4().hex[:8]}"
    admin = create_engine(url)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.commit()
    engine = create_engine(f"{url}?options=-csearch_path%3D{schema}")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.commit()
        admin.dispose()


def _db_task(factory, *, due_days_ago, status="open", task_type="renewal"):
    session = factory()
    client = Client(id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван", is_nonresident=False)
    session.add(client)
    session.commit()
    task = Task(
        id=uuid4(), client_id=client.id, title=f"Задача {due_days_ago}", task_type=task_type,
        status=status, start_date=date.today(), due_date=date.today() - timedelta(days=due_days_ago),
        base_start_date=date.today(), base_due_date=date.today() - timedelta(days=due_days_ago),
        recurrence="none", recurrence_years=1,
    )
    session.add(task)
    session.commit()
    task_id = task.id
    session.close()
    return task_id


def _overdue(factory, **kwargs):
    """Run the feed in its own session and close it, so the fixture can drop the schema."""
    with factory() as session:
        return automation_feeds.overdue_tasks_feed(session, today=date.today(), **kwargs)


def test_renewal_feed_marks_policies_with_and_without_a_task(monkeypatch):
    matched, unmatched = _renewal_row(5), _renewal_row(20)
    task = _fake_task(5, policy_id=matched.policy_id)
    monkeypatch.setattr(
        automation_feeds, "list_renewal_candidates", lambda *a, **k: [matched, unmatched]
    )
    feed = automation_feeds.renewal_feed(FakeSession([task]), today=date.today())
    assert feed["counts"] == {"14": 1, "30": 1, "60": 0}
    assert feed["total_premium"] == "16 901,00"
    by_id = {str(item["policy_id"]): item for item in feed["items"]}
    assert by_id[str(matched.policy_id)]["has_renewal_task"] is True
    assert by_id[str(matched.policy_id)]["renewal_task_id"] == task.id
    assert by_id[str(unmatched.policy_id)]["has_renewal_task"] is False
    assert [item["policy_id"] for item in feed["without_task"]] == [unmatched.policy_id]


def test_renewal_feed_keeps_external_and_text_money(monkeypatch):
    rows = [_renewal_row(70, source="external"), _renewal_row(10)]
    monkeypatch.setattr(automation_feeds, "list_renewal_candidates", lambda *a, **k: rows)
    feed = automation_feeds.renewal_feed(FakeSession(), today=date.today())
    items = {str(item["policy_id"]): item for item in feed["items"]}
    assert items[str(rows[0].policy_id)]["is_external"] is True
    assert items[str(rows[1].policy_id)]["end_date"] == (date.today() + timedelta(days=10)).isoformat()


def test_overdue_tasks_feed_filters_statuses_and_dates(database):
    _db_task(database, due_days_ago=1)  # too fresh to escalate
    old_id = _db_task(database, due_days_ago=5, task_type="follow_up")
    _db_task(database, due_days_ago=9, status="completed")
    _db_task(database, due_days_ago=9, status="cancelled")

    feed = _overdue(database)
    ids = {item["task_id"] for item in feed["items"]}
    assert ids == {old_id}  # 1-day overdue, completed and cancelled stay out
    item = feed["items"][0]
    assert item["overdue_days"] == 5 and item["client_name"] == "Иванов Иван"
    assert item["task_type"] == "follow_up" and item["status"] == "open"


def test_overdue_tasks_feed_orders_oldest_first_and_limits(database):
    for n in range(1, 8):
        _db_task(database, due_days_ago=n)
    feed = _overdue(database, days=3, limit=2)
    assert feed["count"] == 2 and feed["days"] == 3
    assert feed["items"][0]["overdue_days"] == 7  # oldest first


def test_in_progress_tasks_are_included(database):
    _db_task(database, due_days_ago=6, status="in_progress")
    feed = _overdue(database)
    assert feed["count"] == 1


def test_invalid_parameters_are_rejected():
    session = FakeSession()
    for kwargs in ({"window_days": 0}, {"window_days": 366}):
        try:
            automation_feeds.renewal_feed(session, today=date.today(), **kwargs)
        except ValueError:
            continue
        raise AssertionError(kwargs)
    try:
        automation_feeds.overdue_tasks_feed(session, days=0)
    except ValueError:
        return
    raise AssertionError("days=0 accepted")


def test_endpoints_require_the_automation_token():
    """No database is touched: the token check reads the registry through the fake session."""
    client = TestClient(api.app)
    client.app.dependency_overrides[get_session] = lambda: FakeSession()
    try:
        assert client.get("/api/automation/renewals").status_code == 401
        assert client.get("/api/automation/tasks/overdue").status_code == 401
    finally:
        client.app.dependency_overrides.clear()


def test_endpoints_validate_parameters():
    client = TestClient(api.app)
    client.app.dependency_overrides[get_session] = lambda: FakeSession()
    client.app.dependency_overrides[api.require_automation_token] = lambda: None
    try:
        assert client.get("/api/automation/renewals?window=0").status_code == 422
        assert client.get("/api/automation/tasks/overdue?days=0").status_code == 422
    finally:
        client.app.dependency_overrides.clear()


def test_workflow_examples_point_at_the_new_routes():
    for name, route in (
        ("renewal-control.workflow.json", "/api/automation/renewals"),
        ("overdue-escalation.workflow.json", "/api/automation/tasks/overdue"),
    ):
        data = json.loads((DOCS / name).read_text(encoding="utf-8"))
        blob = json.dumps(data, ensure_ascii=False)
        assert route in blob
        assert "http://127.0.0.1:8898" in blob
