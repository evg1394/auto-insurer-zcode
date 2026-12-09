"""Per-block editing drawers on the client card and the endorsement warning."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _overview():
    return SimpleNamespace(
        name="Иванов Иван Петрович", client=SimpleNamespace(id=uuid4()),
        client_type_label="Физическое лицо", primary_phone="+7 999 000-00-00",
        whatsapp_url="https://wa.me/79990000000", edit_url="/clients?open=1&edit=1",
        contacts=[], active_policies_count=1, premium_text="42 000,00", commission_text="8 400,00",
        open_tasks_count=0,
        addresses=[SimpleNamespace(id=uuid4(), is_current=True, full_address="Тверь, Советская, 1")],
        licenses=[], vehicles=[SimpleNamespace(
            id=uuid4(), make="Toyota", model="Camry", year=2020,
            registration_number="А123ВС777", vin="JT2BF22K1W0123456",
        )],
        documents=[], document_labels={}, policies_active=[], policies_archive=[],
        next_step=None, next_step_days=None, requests=[], timeline=[], coverage=[], quotes=[],
        notes=[],
    )


def test_every_editable_block_has_its_own_button(monkeypatch):
    overview = _overview()
    monkeypatch.setattr(web, "client_overview", lambda session, client_id: overview)
    body = TestClient(api.app).get(f"/clients/{overview.client.id}").text
    for block in ("personal", "address", "license", "vehicle"):
        assert f'data-edit-block="{block}"' in body, block
    assert f'data-edit-vehicle="{overview.vehicles[0].id}"' in body
    assert "data-block-drawer" in body and "data-block-form" in body
    assert "data-block-warning" in body and "client-blocks.js" in body
    assert f'data-client-name="{overview.name}"' in body


def test_block_drawer_uses_the_existing_services():
    script = (STATIC / "client-blocks.js").read_text(encoding="utf-8")
    assert "'/api/clients/' + clientId" in script
    assert "/addresses" in script and "/driver-licenses" in script
    assert "/api/vehicles/" in script and "/vehicles'" in script
    assert "'/api/clients/' + clientId + '/driver-licenses'" in script


def test_passport_or_vehicle_change_offers_an_endorsement_task():
    script = (STATIC / "client-blocks.js").read_text(encoding="utf-8")
    assert "passportFields" in script
    assert "passport_series" in script and "passport_number" in script
    assert "/api/clients/' + clientId + '/policies'" in script
    assert "Есть действующие полисы" in script
    assert "Изменение данных в полисе: " in script
    assert "'/api/tasks'" in script
    assert "task_type: 'policy'" in script
    assert "Продолжить без задачи" in script


def test_vehicle_payload_keeps_the_documents_it_does_not_edit():
    script = (STATIC / "client-blocks.js").read_text(encoding="utf-8")
    for name in ("pts_type", "sts_series", "special_document_mode", "vehicle_category"):
        assert name in script, name
    assert "VEHICLE_FIELDS" in script


def test_block_forms_have_russian_labels_and_validation():
    script = (STATIC / "client-blocks.js").read_text(encoding="utf-8")
    for label in ("Фамилия", "Серия паспорта", "Кем выдано", "Категории", "Госномер", "VIN"):
        assert label in script, label
    assert "Не удалось сохранить изменения." in script
    assert "Данные клиента сохранены." in script
    assert "message-drawer-open" in script


def test_endorsement_task_is_created_through_the_existing_api(monkeypatch):
    from datetime import date, datetime

    client_id, task_id = uuid4(), uuid4()
    captured = {}

    def build_task(data):
        captured["data"] = data
        return SimpleNamespace(
            id=task_id, client_id=data.client_id, client_name="Иванов Иван Петрович",
            request_id=None, request_title=None, title=data.title,
            description=data.description, status="open", task_type=data.task_type,
            start_date=data.start_date, due_date=data.due_date, recurrence="none",
            recurrence_years=1, schedule_manually_edited=False, completed_at=None,
            created_at=datetime(2026, 11, 19, 9), updated_at=datetime(2026, 11, 19, 9),
        )

    monkeypatch.setattr(api, "create_task", lambda session, data: build_task(data))
    response = TestClient(api.app).post(
        "/api/tasks",
        json={
            "client_id": str(client_id),
            "title": "Изменение данных в полисе: Иванов Иван Петрович",
            "task_type": "policy",
            "start_date": date(2026, 11, 19).isoformat(),
            "due_date": date(2026, 11, 20).isoformat(),
        },
    )
    assert response.status_code == 201
    assert captured["data"].task_type == "policy"
    assert captured["data"].title.startswith("Изменение данных в полисе")


def test_licence_category_rows_are_reused_on_update():
    from datetime import date

    from auto_insurer.schemas import DriverLicenseCategoryCreate, DriverLicenseCreate
    from auto_insurer.services.driver_licenses import _replace_categories

    existing_b = SimpleNamespace(
        category="B", experience_start_date=date(2010, 1, 1), expiry_date=None, restrictions=None
    )
    record = SimpleNamespace(categories=[existing_b])
    data = DriverLicenseCreate(
        series="4512",
        number="345678",
        issue_date=date(2015, 6, 1),
        categories=[
            DriverLicenseCategoryCreate(category="B", experience_start_date=date(2010, 1, 1)),
            DriverLicenseCategoryCreate(category="C", experience_start_date=date(2015, 6, 1)),
        ],
    )
    _replace_categories(record, data)
    assert record.categories[0] is existing_b
    assert existing_b.experience_start_date == date(2010, 1, 1)
    assert [item.category for item in record.categories] == ["B", "C"]


def test_client_card_asset_version_was_bumped():
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "app.css') }}?v=20261207-18" in page
    assert "client-blocks.js') }}?v=20261207-3" in page


def test_driver_license_checkboxes_are_not_stretched():
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert '.block-field input:not([type="checkbox"]):not([type="radio"])' in css


def test_driver_license_block_explains_that_it_replaces_the_current_card():
    script = (STATIC / "client-blocks.js").read_text(encoding="utf-8")
    assert "Редактирование ВУ" in script
    assert "сохранение заменит его данные" in script
    assert "добавьте новое ВУ в полной карточке клиента" in script


def test_timeline_is_capped_and_scrolls_instead_of_growing_the_page():
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert ".client360-timeline { display: grid; gap: 10px; max-height: 520px; overflow-y: auto;" in css
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "Показаны последние 25 событий." in page
