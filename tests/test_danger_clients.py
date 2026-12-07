"""«Данные» → «Опасная зона»: a compact, searchable client list instead of a huge grid."""
from pathlib import Path

from auto_insurer.services.clients import list_clients

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


class _Rows:
    def all(self):
        return []


class _Session:
    def __init__(self):
        self.sql = []

    def scalars(self, statement):
        self.sql.append(str(statement))
        return _Rows()


def test_list_clients_searches_names_organizations_and_phones():
    session = _Session()
    list_clients(session, limit=50, q="иван")
    sql = session.sql[0]
    assert "client_contacts" in sql and "LIKE" in sql and "DISTINCT" in sql
    assert "limit" in sql.lower()


def test_list_clients_without_a_limit_has_no_limit_clause():
    session = _Session()
    list_clients(session, limit=None)
    assert "LIMIT" not in session.sql[0].upper()


def test_list_clients_without_a_query_does_not_join_contacts():
    session = _Session()
    list_clients(session)
    assert "client_contacts" not in session.sql[0]


def test_data_page_has_search_selection_and_count():
    page = (WEB / "templates" / "data.html").read_text(encoding="utf-8")
    assert 'id="danger-client-search"' in page
    assert 'id="danger-select-visible"' in page
    assert 'id="danger-selected-count"' in page
    assert "danger-clients-tools" in page


def test_danger_script_searches_on_the_server_and_keeps_the_selection():
    script = (WEB / "static" / "danger-zone.js").read_text(encoding="utf-8")
    assert "encodeURIComponent(query)" in script
    assert "search.addEventListener('input'" in script and "250" in script
    assert "new Set()" in script and "selected.has(client.id)" in script
    assert "refreshSelectionState" in script and "Выбрано: " in script
    assert "clientPhone" in script


def test_client_list_is_a_single_scrollable_column():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".danger-clients { display: flex; flex-direction: column;" in css
    assert "max-height: 260px" in css
    assert ".danger-client-name { overflow: hidden; text-overflow: ellipsis;" in css
