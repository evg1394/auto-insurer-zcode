"""Agent notes on the client card: the pure pieces, the API and the page wiring."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api, web
from auto_insurer.schemas import ClientNoteCreate, ClientNoteUpdate
from auto_insurer.services.client_360 import _note_preview, _timeline

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _note(**overrides):
    values = {
        "id": uuid4(),
        "client_id": uuid4(),
        "body": "Перезвонить после 18:00",
        "pinned": False,
        "created_at": datetime(2026, 11, 18, 10, 30),
        "updated_at": datetime(2026, 11, 18, 10, 30),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_note_preview_collapses_spaces_and_truncates():
    body = "Первая строка\n\nвторая   строка"
    assert _note_preview(body) == "Первая строка вторая строка"
    assert _note_preview("я" * 120).endswith("…")
    assert len(_note_preview("я" * 120)) == 90


def test_timeline_shows_notes_newest_first():
    notes = [
        _note(body="Старая заметка", created_at=datetime(2026, 11, 10, 9)),
        _note(body="Свежая заметка", created_at=datetime(2026, 11, 17, 9)),
    ]
    events = _timeline("c1", [], [], [], [], [], [], notes)
    assert [event.kind for event in events] == ["note", "note"]
    assert events[0].title == "Свежая заметка"
    assert events[0].kind_label == "Заметка"


def test_note_schema_strips_text_and_rejects_empty():
    assert ClientNoteCreate(body="  Важно  ").body == "Важно"
    with pytest.raises(ValidationError):
        ClientNoteCreate(body="   ")
    assert ClientNoteUpdate(pinned=True).pinned is True
    with pytest.raises(ValidationError):
        ClientNoteUpdate()


def test_notes_are_rendered_on_the_client_page(monkeypatch):
    overview = SimpleNamespace(
        name="Иванов Иван Петрович", client=SimpleNamespace(id=uuid4()),
        client_type_label="Физическое лицо", primary_phone=None, whatsapp_url=None,
        edit_url="/clients?open=1&edit=1", contacts=[], active_policies_count=0,
        premium_text="0", commission_text="0", open_tasks_count=0, addresses=[],
        licenses=[], vehicles=[], documents=[], document_labels={}, policies_active=[],
        policies_archive=[], next_step=None, next_step_days=None, requests=[],
        timeline=[], coverage=[], quotes=[],
        notes=[_note(body="Перезвонить после 18:00", pinned=True)],
    )
    monkeypatch.setattr(web, "client_overview", lambda session, client_id: overview)
    body = TestClient(api.app).get(f"/clients/{overview.client.id}").text
    assert "Заметки агента" in body and "Перезвонить после 18:00" in body
    assert "data-note-form" in body and "data-note-pin" in body
    assert "Открепить" in body and "is-pinned" in body
    assert "client-notes.js" in body


def test_notes_api_lists_and_creates(monkeypatch):
    client_id = uuid4()
    note = _note(client_id=client_id)
    monkeypatch.setattr(api, "get_client", lambda session, identifier: object())
    monkeypatch.setattr(api, "list_client_notes", lambda session, identifier: [note])
    response = TestClient(api.app).get(f"/api/clients/{client_id}/notes")
    assert response.status_code == 200
    assert response.json()[0]["body"] == note.body

    monkeypatch.setattr(api, "create_client_note", lambda session, identifier, data: note)
    created = TestClient(api.app).post(
        f"/api/clients/{client_id}/notes", json={"body": "Новая заметка"}
    )
    assert created.status_code == 201
    assert created.json()["id"] == str(note.id)


def test_notes_api_validates_and_reports_missing(monkeypatch):
    client_id = uuid4()
    monkeypatch.setattr(api, "get_client", lambda session, identifier: None)
    assert TestClient(api.app).get(f"/api/clients/{client_id}/notes").status_code == 404

    monkeypatch.setattr(api, "get_client", lambda session, identifier: object())
    monkeypatch.setattr(api, "create_client_note", lambda session, identifier, data: None)
    assert TestClient(api.app).post(
        f"/api/clients/{client_id}/notes", json={"body": "Текст"}
    ).status_code == 404

    for payload in ({"body": "   "}, {"body": ""}, {"pinned": True}):
        assert TestClient(api.app).post(
            f"/api/clients/{client_id}/notes", json=payload
        ).status_code == 422


def test_notes_api_updates_pins_and_deletes(monkeypatch):
    client_id, note_id = uuid4(), uuid4()
    note = _note(id=note_id, client_id=client_id, pinned=True)
    monkeypatch.setattr(api, "update_client_note", lambda session, cid, nid, data: note)
    updated = TestClient(api.app).put(
        f"/api/clients/{client_id}/notes/{note_id}", json={"pinned": True}
    )
    assert updated.status_code == 200 and updated.json()["pinned"] is True

    monkeypatch.setattr(api, "update_client_note", lambda session, cid, nid, data: None)
    assert TestClient(api.app).put(
        f"/api/clients/{client_id}/notes/{note_id}", json={"pinned": False}
    ).status_code == 404

    monkeypatch.setattr(api, "delete_client_note", lambda session, cid, nid: True)
    assert TestClient(api.app).delete(f"/api/clients/{client_id}/notes/{note_id}").status_code == 204

    monkeypatch.setattr(api, "delete_client_note", lambda session, cid, nid: False)
    assert TestClient(api.app).delete(f"/api/clients/{client_id}/notes/{note_id}").status_code == 404


def test_notes_ui_files_are_wired():
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "data-client-notes" in page and "data-client-id" in page
    assert "client-notes.js') }}?v=" in page
    assert "app.css') }}?v=20261207-19" in page
    script = (STATIC / "client-notes.js").read_text(encoding="utf-8")
    assert "/notes" in script and "data-note-pin" in script
    assert "Заметок нет" in (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "client_notes" in (ROOT / "src/auto_insurer/models.py").read_text(encoding="utf-8")


def test_notes_migration_is_linked_to_the_previous_revision():
    migration = (ROOT / "alembic/versions/0036_client_notes.py").read_text(encoding="utf-8")
    assert 'revision = "0036_client_notes"' in migration
    assert 'down_revision = "0035_request_stages"' in migration
    assert "op.create_table" in migration and "op.drop_table" in migration


def test_note_list_scrolls_after_about_three_notes():
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert ".note-list { display: grid; gap: 10px; max-height: 340px; overflow-y: auto;" in css
    assert "overscroll-behavior: contain" in css
