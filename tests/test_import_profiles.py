"""Saved import column profiles: schema, matching, API and page wiring."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api
from auto_insurer.schemas import ImportProfileCreate, ImportProfileUpdate
from auto_insurer.services.import_profiles import apply_profile_mapping, profile_field_keys

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _profile(**overrides):
    values = {
        "id": uuid4(),
        "name": "Выгрузка из старой CRM",
        "kind": "clients",
        "mapping": {"last_name": "Фамилия", "phone": "Телефон"},
        "options": {"duplicate_mode": "skip"},
        "created_at": datetime(2026, 11, 19, 10),
        "updated_at": datetime(2026, 11, 19, 10),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_profile_schema_cleans_and_rejects_empty_mappings():
    profile = ImportProfileCreate(
        name="  Профиль  ", kind="clients",
        mapping={"last_name": " Фамилия ", "": "Пусто", "phone": ""},
    )
    assert profile.name == "Профиль"
    assert profile.mapping == {"last_name": "Фамилия"}
    with pytest.raises(ValidationError):
        ImportProfileCreate(name="Профиль", kind="clients", mapping={})
    with pytest.raises(ValidationError):
        ImportProfileCreate(name=" ", kind="clients", mapping={"last_name": "Фамилия"})
    with pytest.raises(ValidationError):
        ImportProfileCreate(name="Профиль", kind="leads", mapping={"last_name": "Фамилия"})
    assert ImportProfileUpdate(mapping={"last_name": "Фамилия"}).mapping
    with pytest.raises(ValidationError):
        ImportProfileUpdate()


def test_apply_profile_mapping_matches_headers_loosely():
    mapping = {"last_name": "Фамилия", "phone": "Телефон", "email": "Почта"}
    applied, missing = apply_profile_mapping(
        mapping, ["фамилия ", "ТЕЛЕФОН", "Комментарий"]
    )
    assert applied == {"last_name": "фамилия ", "phone": "ТЕЛЕФОН"}
    assert missing == ["Почта"]


def test_apply_profile_mapping_ignores_yo_and_punctuation():
    applied, missing = apply_profile_mapping(
        {"passport_issued_by": "Кем выдан (МВД)"}, ["Кем выдан МВД"]
    )
    assert applied == {"passport_issued_by": "Кем выдан МВД"}
    assert missing == []


def test_profile_field_keys_follow_the_import_kind():
    assert "last_name" in profile_field_keys("clients")
    assert "title" in profile_field_keys("tasks")
    assert "last_name" not in profile_field_keys("tasks")


def test_import_profiles_api_crud(monkeypatch):
    profile = _profile()
    monkeypatch.setattr(api, "list_import_profiles", lambda session, kind=None: [profile])
    listed = TestClient(api.app).get("/api/import-profiles?kind=clients")
    assert listed.status_code == 200
    assert listed.json()[0]["name"] == "Выгрузка из старой CRM"

    assert TestClient(api.app).get("/api/import-profiles?kind=leads").status_code == 400

    monkeypatch.setattr(api, "create_import_profile", lambda session, data: profile)
    created = TestClient(api.app).post(
        "/api/import-profiles",
        json={"name": "Профиль", "kind": "clients", "mapping": {"last_name": "Фамилия"}},
    )
    assert created.status_code == 201

    def duplicate(session, data):
        raise ValueError("Профиль с таким названием уже есть.")

    monkeypatch.setattr(api, "create_import_profile", duplicate)
    assert TestClient(api.app).post(
        "/api/import-profiles",
        json={"name": "Профиль", "kind": "clients", "mapping": {"last_name": "Фамилия"}},
    ).status_code == 400

    monkeypatch.setattr(api, "update_import_profile", lambda session, pid, data: profile)
    assert TestClient(api.app).put(
        "/api/import-profiles/" + str(profile.id), json={"name": "Другое имя"}
    ).status_code == 200

    monkeypatch.setattr(api, "update_import_profile", lambda session, pid, data: None)
    assert TestClient(api.app).put(
        "/api/import-profiles/" + str(uuid4()), json={"name": "Другое имя"}
    ).status_code == 404

    monkeypatch.setattr(api, "delete_import_profile", lambda session, pid: True)
    assert TestClient(api.app).delete(
        "/api/import-profiles/" + str(profile.id)
    ).status_code == 204

    monkeypatch.setattr(api, "delete_import_profile", lambda session, pid: False)
    assert TestClient(api.app).delete(
        "/api/import-profiles/" + str(uuid4())
    ).status_code == 404


def test_import_profiles_endpoint_requires_a_mapping():
    response = TestClient(api.app).post(
        "/api/import-profiles", json={"name": "Профиль", "kind": "clients", "mapping": {}}
    )
    assert response.status_code == 422


def test_import_page_has_profile_controls():
    page = (TEMPLATES / "import.html").read_text(encoding="utf-8")
    assert "import-profile-select" in page and "import-profile-apply" in page
    assert "import-profile-save" in page and "import-profile-delete" in page
    assert "import-profile-name" in page and "import-profile-hint" in page
    assert "import.js') }}?v=20261119-2" in page
    assert "app.css') }}?v=20261207-17" in page


def test_import_script_applies_and_saves_profiles():
    script = (STATIC / "import.js").read_text(encoding="utf-8")
    assert "/api/import-profiles" in script
    assert "applyProfile" in script and "saveProfile" in script and "deleteProfile" in script
    assert "normalizeHeader" in script and "не найдены колонки" in script
    assert "Не удалось сохранить профиль." in script


def test_import_profiles_migration_chain():
    migration = (ROOT / "alembic/versions/0038_import_profiles.py").read_text(encoding="utf-8")
    assert 'revision = "0038_import_profiles"' in migration
    assert 'down_revision = "0037_message_templates"' in migration
    assert "import_profiles" in migration and "op.drop_table" in migration
