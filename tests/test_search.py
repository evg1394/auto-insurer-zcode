"""Dashboard search: clients, requests and policies in one list."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.models import InsuranceRequest, IssuedPolicy
from auto_insurer.services import search as search_service
from auto_insurer.services.clients import search_clients
from auto_insurer.services.search import search_everything

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class _Rows:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, requests=(), policies=()):
        self.requests = requests
        self.policies = policies

    def execute(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        if entity is InsuranceRequest:
            return _Rows(self.requests)
        if entity is IssuedPolicy:
            return _Rows(self.policies)
        return _Rows([])


def _client_result(name, match_type="Фамилия / имя", match_value="Иванов"):
    return SimpleNamespace(id=uuid4(), name=name, match_type=match_type, match_value=match_value)


def test_clients_requests_and_policies_are_found(monkeypatch):
    client = _client_result("Иванов Иван Петрович")
    request_id, client_id = uuid4(), uuid4()
    policy_id = uuid4()
    monkeypatch.setattr(search_service, "search_clients", lambda *a, **k: [client])
    session = FakeSession(
        requests=[(request_id, "ОСАГО — Иванов Иван", client_id, "Иванов", "Иван", None)],
        policies=[(policy_id, request_id, client_id, "Росгосстрах", "ОСАГО", "XXX 0123456789",
                   "person", "Иванов", "Иван", None, None, None, None, None, None)],
    )
    results = search_everything(session, "иванов")
    kinds = [item.kind for item in results]
    assert kinds == ["client", "request", "policy"]
    assert results[1].url == f"/requests/{request_id}"
    assert results[2].subtitle == "№ XXX 0123456789 — Иванов Иван"
    assert results[2].url == f"/requests/{request_id}"


def test_too_short_query_returns_nothing():
    assert search_everything(FakeSession(), "и") == []


def test_policy_match_names_the_field(monkeypatch):
    monkeypatch.setattr(search_service, "search_clients", lambda *a, **k: [])
    client_id, request_id = uuid4(), uuid4()
    session = FakeSession(
        policies=[
            (uuid4(), request_id, client_id, "Росгосстрах", "ОСАГО", "XXX 0123456789",
             "person", "Иванов", "Иван", None, None, None, None, None, None),
            (uuid4(), None, client_id, "АльфаСтрахование", "ОСАГО", None,
             "person", "Петрова", "Мария", None, None, None, None, None, None),
        ]
    )
    by_number = search_everything(session, "0123456789")
    assert by_number[0].match_type == "Номер полиса"
    by_insurer = search_everything(session, "Альфа")
    assert all(item.match_type == "Страховая" for item in by_insurer)
    assert f"/clients?open={client_id}" in [item.url for item in by_insurer]


def test_limit_is_respected(monkeypatch):
    items = [_client_result(f"Клиент {index}") for index in range(5)]
    monkeypatch.setattr(search_service, "search_clients", lambda *a, **k: items)
    results = search_everything(FakeSession(), "клиент", limit=3)
    assert len(results) == 3


def test_api_search_returns_the_list(monkeypatch):
    api.app.dependency_overrides[get_session] = lambda: object()
    monkeypatch.setattr(
        api,
        "search_everything",
        lambda session, q, limit: [
            SimpleNamespace(kind="client", id=uuid4(), title="Иванов", subtitle="Фамилия: Иванов",
                            url="/clients?open=1", match_type="Фамилия / имя", match_value="Иванов")
        ],
    )
    try:
        response = TestClient(api.app).get("/api/search?q=иванов")
        assert response.status_code == 200
        assert response.json()[0]["kind"] == "client"
        assert TestClient(api.app).get("/api/search?q=и").status_code == 422
    finally:
        api.app.dependency_overrides.clear()


def test_dashboard_uses_the_new_search_and_has_keyboard_support():
    page = (WEB / "templates" / "index.html").read_text(encoding="utf-8")
    assert "/search-ui.js" in page
    script = (WEB / "static" / "search-ui.js").read_text(encoding="utf-8")
    assert "/api/search?q=" in script
    assert "ArrowDown" in script and "ArrowUp" in script and "Enter" in script
    assert "ctrlKey" in script and "metaKey" in script
    assert "innerHTML" not in script


class _CapturingSession:
    def __init__(self, rows=(), sql_log=None):
        self.rows = list(rows)
        self.sql_log = sql_log if sql_log is not None else []

    def execute(self, statement):
        from sqlalchemy.dialects import postgresql

        self.sql_log.append(str(statement.compile(dialect=postgresql.dialect())))
        return iter(self.rows)


def _client_row(email=None, passport=None):
    series, _, number = (passport or "").partition(" ")
    return (
        uuid4(), "person", None, "Иванов", "Иван", None, "+79123456789",
        None, None, email, series or None, number or None,
    )


def test_email_is_searchable_and_labelled():
    session = _CapturingSession([_client_row(email="ivanov@example.ru",
                                              passport="4512 345678")])
    results = search_clients(session, "ivanov@example.ru")
    assert len(results) == 1
    assert results[0].match_type == "E-mail"
    assert results[0].match_value == "ivanov@example.ru"


def test_passport_is_searchable_with_and_without_spaces():
    session = _CapturingSession([_client_row(passport="4512 345678")])
    for query in ("4512 345678", "4512345678"):
        results = search_clients(session, query)
        assert results and results[0].match_type == "Паспорт", query
        assert results[0].match_value == "4512 345678"


def test_search_sql_joins_email_contacts_and_uses_passport_columns():
    log = []
    search_clients(_CapturingSession(sql_log=log), "иванов")
    sql = log[0]
    assert "passport_series" in sql and "passport_number" in sql
    assert "client_contacts AS client_contacts_1" in sql
    assert sql.count("client_contacts") >= 2
