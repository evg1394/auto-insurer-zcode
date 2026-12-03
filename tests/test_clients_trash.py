"""Trash for archived clients: list what «Удалить карточку» hid, and restore it."""
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.services.clients import list_archived_clients, restore_client

ROOT = Path(__file__).resolve().parents[1]


class _ListSession:
    def __init__(self, rows):
        self.rows = rows
        self.sql = []

    def scalars(self, statement):
        self.sql.append(str(statement))
        return SimpleNamespace(all=lambda: self.rows)


class _RestoreSession:
    def __init__(self, client):
        self.client = client
        self.committed = 0

    def get(self, model, key):
        return self.client

    def commit(self):
        self.committed += 1


def test_list_archived_clients_only_returns_hidden_cards():
    client = SimpleNamespace(id=uuid4(), archived_at=datetime.now(UTC))
    session = _ListSession([client])
    assert list_archived_clients(session) == [client]
    assert "archived_at IS NOT NULL" in session.sql[0]


def test_restore_client_clears_the_archive_mark():
    client = SimpleNamespace(archived_at=datetime.now(UTC))
    session = _RestoreSession(client)
    assert restore_client(session, uuid4()) is True
    assert client.archived_at is None
    assert session.committed == 1


def test_restore_client_rejects_missing_and_active_clients():
    assert restore_client(_RestoreSession(None), uuid4()) is False
    active = SimpleNamespace(archived_at=None)
    assert restore_client(_RestoreSession(active), uuid4()) is False


def test_trash_routes_exist():
    api = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    assert '"/api/trash/clients"' in api
    assert '"/api/clients/{client_id}/restore"' in api
