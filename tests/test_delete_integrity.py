"""Deletion integrity: no ghost tasks or zombie requests after a delete."""
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from auto_insurer.services import automation, issued_policies, requests

ROOT = Path(__file__).resolve().parents[1]


class _DeleteSession:
    def __init__(self, request, policy=None, tasks=None):
        self.request, self.policy, self.tasks = request, policy, tasks or []
        self.deleted, self.commits = [], 0

    def get(self, model, key):
        return self.request

    def scalar(self, statement):
        return self.policy

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.tasks)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.commits += 1


def test_delete_request_blocks_when_a_policy_exists():
    request = SimpleNamespace(id=uuid4())
    session = _DeleteSession(request, policy=uuid4())
    with pytest.raises(ValueError, match="полис"):
        requests.delete_request(session, request.id)
    assert session.deleted == [] and session.commits == 0


def test_delete_request_cancels_open_tasks_and_takes_safety_copy(monkeypatch):
    from auto_insurer.services import maintenance

    monkeypatch.setattr(maintenance, "write_safety_copy", lambda session: "data/backups/x.json")
    request = SimpleNamespace(id=uuid4())
    task = SimpleNamespace(status="in_progress", completed_at=None)
    session = _DeleteSession(request, policy=None, tasks=[task])
    assert requests.delete_request(session, request.id) is True
    assert task.status == "cancelled" and task.completed_at is not None
    assert session.deleted == [request] and session.commits == 1


def test_cancelling_request_cancels_its_active_policies(monkeypatch):
    synced = []
    monkeypatch.setattr(
        issued_policies, "_sync_renewal_task", lambda session, policy: synced.append(policy)
    )
    policy = SimpleNamespace(status="active")
    session = SimpleNamespace(scalars=lambda statement: SimpleNamespace(all=lambda: [policy]))
    assert issued_policies.cancel_request_policies(session, uuid4()) == 1
    assert policy.status == "cancelled" and synced == [policy]


class _PolicyDeleteSession:
    def __init__(self, policy, request, tasks=None):
        self.policy, self.request, self.tasks = policy, request, tasks or []
        self.added, self.deleted, self.commits = [], [], 0

    def get(self, model, key):
        from auto_insurer.models import InsuranceRequest, IssuedPolicy

        if model is IssuedPolicy:
            return self.policy
        if model is InsuranceRequest:
            return self.request
        return None

    def scalar(self, statement):
        return None

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.tasks)

    def add(self, obj):
        self.added.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.commits += 1

    def refresh(self, obj):
        pass


def _policy(**overrides):
    values = {
        "id": uuid4(), "client_id": uuid4(), "request_id": uuid4(), "vehicle_id": None,
        "quote_id": None, "insurer_name": "Демо", "product_name": "ОСАГО",
        "policy_number": "P-1", "status": "issued", "payment_status": "paid",
        "source": "crm", "premium_amount": Decimal(5000), "commission_amount": None,
        "currency": "RUB", "issued_at": date(2026, 1, 1), "start_date": date(2026, 1, 2),
        "end_date": date(2027, 1, 1), "notes": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_delete_policy_returns_a_zombie_issued_request_to_work(monkeypatch):
    monkeypatch.setattr(issued_policies, "write_safety_copy", lambda session: "data/backups/x.json")
    request = SimpleNamespace(
        id=uuid4(), status="issued", closed_at=None, client_id=uuid4(), title="ОСАГО",
    )
    policy = _policy(request_id=request.id)
    session = _PolicyDeleteSession(policy, request)
    result = issued_policies.delete_policy(session, policy.id)
    assert result["deleted"] is True
    assert policy in session.deleted
    assert request.status == "awaiting_payment"


def test_crm_policy_renewal_task_does_not_claim_it_was_issued_elsewhere():
    crm = SimpleNamespace(end_date=date(2027, 6, 1), source="crm")
    external = SimpleNamespace(end_date=date(2027, 6, 1), source="external")
    assert "не у нас" not in automation._client_renewal_description(crm)
    assert "не у нас" in automation._client_renewal_description(external)


def test_deletion_helpers_are_wired():
    request_source = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    assert "cancel_request_policies(session, request.id)" in request_source
    api_source = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    start = api_source.index("def delete_request_endpoint(")
    body = api_source[start:api_source.index('@app.put("/api/requests/{request_id}"', start)]
    assert "except (ValueError, MaintenanceError)" in body
    maintenance = (ROOT / "src/auto_insurer/services/maintenance.py").read_text(encoding="utf-8")
    start = maintenance.index("def delete_all_requests(")
    body = maintenance[start:maintenance.index("def delete_all_documents(")]
    assert 'Task.status.in_(("open", "in_progress"))' in body
