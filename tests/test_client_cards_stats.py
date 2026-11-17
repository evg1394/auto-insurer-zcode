"""Client cards: the numbers shown on each card come from one aggregate query set."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import InsuranceRequest, IssuedPolicy, Task
from auto_insurer.services.client_stats import client_stats

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, *, policies=(), requests=(), tasks=()):
        self.policies = policies
        self.requests = requests
        self.tasks = tasks

    def execute(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        if entity is IssuedPolicy:
            return _Rows(self.policies)
        if entity is InsuranceRequest:
            return _Rows(self.requests)
        if entity is Task:
            return _Rows(self.tasks)
        return _Rows([])


def test_stats_merge_policies_requests_and_tasks():
    client_id = uuid4()
    other = uuid4()
    session = FakeSession(
        policies=[(client_id, 2, date(2027, 11, 30)), (other, 1, date(2026, 12, 15))],
        requests=[(client_id, 3)],
        tasks=[(client_id, 4)],
    )
    result = {item.client_id: item for item in client_stats(session, today=date(2026, 11, 17))}
    assert result[client_id].policies_total == 2
    assert result[client_id].next_policy_end == date(2027, 11, 30)
    assert result[client_id].open_requests == 3
    assert result[client_id].open_tasks == 4
    assert result[other].policies_total == 1
    assert result[other].open_requests == 0


def test_client_without_any_rows_is_not_returned():
    assert client_stats(FakeSession(), today=date(2026, 11, 17)) == []


def test_api_returns_the_stats(monkeypatch):
    client_id = uuid4()
    api.app.dependency_overrides[get_session] = lambda: object()
    monkeypatch.setattr(
        api,
        "client_stats",
        lambda session: [
            SimpleNamespace(client_id=client_id, policies_total=1,
                            next_policy_end=date(2027, 11, 30), open_requests=2, open_tasks=0)
        ],
    )
    try:
        response = TestClient(api.app).get("/api/clients/stats")
        assert response.status_code == 200
        payload = response.json()[0]
        assert payload["policies_total"] == 1
        assert payload["next_policy_end"] == "2027-11-30"
        assert payload["open_requests"] == 2
    finally:
        api.app.dependency_overrides.clear()


def test_clients_page_loads_the_cards_script_and_css_shows_the_stats():
    page = (WEB / "templates" / "clients.html").read_text(encoding="utf-8")
    assert "/client-cards.js" in page
    script = (WEB / "static" / "client-cards.js").read_text(encoding="utf-8")
    assert "/api/clients/stats" in script
    assert "innerHTML" not in script
    assert "textContent" in script
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".client-card-stats" in css
    assert 'grid-template-columns: repeat(auto-fill, minmax(340px, 1fr))' in css
    assert ':root[data-client-view="cards"] .client-card-stats { display: flex; }' in css
