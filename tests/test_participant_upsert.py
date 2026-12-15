"""Adding a participant again updates the existing row instead of recreating it."""
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.schemas import RequestParticipantCreate
from auto_insurer.services import requests

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class _Query:
    def filter(self, *args, **kwargs):
        return self

    def update(self, *args, **kwargs):
        return 0


class _Session:
    def __init__(self, client, existing=None):
        self.client, self.existing = client, existing
        self.added, self.commits, self._scalar_calls = [], 0, 0

    def get(self, model, key):
        return SimpleNamespace(id=key)

    def scalar(self, statement):
        self._scalar_calls += 1
        return self.client if self._scalar_calls == 1 else self.existing

    def query(self, model):
        return _Query()

    def add(self, obj):
        if getattr(obj, "created_at", None) is None:
            obj.created_at = datetime.now(UTC)
        self.added.append(obj)

    def flush(self):
        pass

    def commit(self):
        self.commits += 1

    def refresh(self, obj):
        pass


def _client():
    return SimpleNamespace(
        id=uuid4(), archived_at=None, last_name="Иванов", first_name="Иван", middle_name=None,
    )


def test_same_participant_is_updated_in_place(monkeypatch):
    monkeypatch.setattr(requests, "_sync_driver_application_experience", lambda *a, **k: None)
    client = _client()
    existing = SimpleNamespace(
        id=uuid4(), request_id=uuid4(), client_id=client.id, role="policyholder",
        role_data_json=None, is_primary=False, created_at=datetime.now(UTC), ended_at=None,
        client=client,
    )
    session = _Session(client, existing=existing)
    result = requests.add_request_participant(
        session, existing.request_id,
        RequestParticipantCreate(client_id=client.id, role="policyholder", is_primary=True),
    )
    assert session.added == []
    assert existing.is_primary is True
    assert result.id == existing.id


def test_new_participant_is_created_when_absent(monkeypatch):
    monkeypatch.setattr(requests, "_sync_driver_application_experience", lambda *a, **k: None)
    client = _client()
    session = _Session(client, existing=None)
    request_id = uuid4()
    requests.add_request_participant(
        session, request_id,
        RequestParticipantCreate(client_id=client.id, role="policyholder", is_primary=True),
    )
    assert len(session.added) == 1
    assert session.added[0].role == "policyholder"


def test_request_save_keeps_existing_participants_instead_of_wiping_them():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    assert "participants: participantsToSave" in script
    assert "/requests/full" in script
