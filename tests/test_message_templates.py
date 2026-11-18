"""Message templates: placeholders, messenger links, API, page wiring."""
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from auto_insurer import api, web
from auto_insurer.schemas import (
    ComposeMessageRequest,
    MessageTemplateCreate,
    MessageTemplateUpdate,
    SentMessageCreate,
)
from auto_insurer.services import message_templates as service

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
STATIC = ROOT / "src/auto_insurer/web/static"


def _template(**overrides):
    values = {
        "id": uuid4(),
        "name": "Продление полиса",
        "body": "Здравствуйте, {{client_name}}! Полис {{insurer}} до {{policy_end_date}}.",
        "created_at": datetime(2026, 11, 19, 9),
        "updated_at": datetime(2026, 11, 19, 9),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def _composed(**overrides):
    values = {
        "template_name": "Продление полиса",
        "text": "Здравствуйте, Иванов Иван Петрович! Полис Росгосстрах до 29.11.2026.",
        "client_name": "Иванов Иван Петрович",
        "phone": "+7 999 000-00-00",
        "telegram_contact": "@ivanov",
        "whatsapp_url": "https://wa.me/79990000000?text=%D0%97",
        "telegram_url": "https://t.me/ivanov?text=%D0%97",
    }
    values.update(overrides)
    return service.ComposedMessage(**values)


def _sent(**overrides):
    values = {
        "id": uuid4(),
        "client_id": uuid4(),
        "template_id": uuid4(),
        "channel": "whatsapp",
        "channel_label": "WhatsApp",
        "body": "Здравствуйте!",
        "template_name": "Продление полиса",
        "created_at": datetime(2026, 11, 19, 9),
    }
    values.update(overrides)
    return service.SentMessageView(**values)


def test_render_replaces_known_placeholders_and_keeps_unknown():
    text = service.render_message(
        "Здравствуйте, {{ client_name }}! {{insurer}} до {{policy_end_date}}. {{unknown_var}}",
        {"client_name": "Иванов", "insurer": "Росгосстрах", "policy_end_date": "29.11.2026"},
    )
    assert text == "Здравствуйте, Иванов! Росгосстрах до 29.11.2026. {{unknown_var}}"


def test_whatsapp_and_telegram_links_normalize_contacts():
    assert service.whatsapp_url("8 (999) 000-00-00", "Привет") == (
        "https://wa.me/79990000000?text=%D0%9F%D1%80%D0%B8%D0%B2%D0%B5%D1%82"
    )
    assert service.whatsapp_url("9990000000", "ok") == "https://wa.me/79990000000?text=ok"
    assert service.whatsapp_url(None, "ok") is None
    assert service.telegram_url("@ivanov", "ok") == "https://t.me/ivanov?text=ok"
    assert service.telegram_url("https://t.me/ivanov", "ok") == "https://t.me/ivanov?text=ok"
    assert service.telegram_url(None, "ok") == "tg://msg?text=ok"


def test_template_schemas_validate_names_and_bodies():
    assert MessageTemplateCreate(name="  Оплата ", body="  Текст  ").name == "Оплата"
    with pytest.raises(ValidationError):
        MessageTemplateCreate(name="", body="Текст")
    with pytest.raises(ValidationError):
        MessageTemplateCreate(name="Имя", body="   ")
    assert MessageTemplateUpdate(body="Новый текст").body == "Новый текст"
    with pytest.raises(ValidationError):
        MessageTemplateUpdate()
    assert SentMessageCreate(channel="telegram", body=" Текст ").body == "Текст"
    with pytest.raises(ValidationError):
        SentMessageCreate(channel="fax", body="Текст")


def test_templates_page_renders_list_and_variables(monkeypatch):
    monkeypatch.setattr(web, "list_templates", lambda session: [_template()])
    body = TestClient(api.app).get("/settings/templates").text
    assert "Шаблоны сообщений" in body and "Продление полиса" in body
    assert "data-template-form" in body and "data-insert-variable" in body
    assert "ФИО клиента" in body and "templates.js" in body
    assert "app.css?v=20261119-3" in body


def test_templates_api_crud(monkeypatch):
    template = _template()
    monkeypatch.setattr(api, "list_templates", lambda session: [template])
    listed = TestClient(api.app).get("/api/message-templates")
    assert listed.status_code == 200 and listed.json()[0]["name"] == "Продление полиса"

    monkeypatch.setattr(api, "create_template", lambda session, data: template)
    created = TestClient(api.app).post(
        "/api/message-templates", json={"name": "Новый", "body": "Текст"}
    )
    assert created.status_code == 201

    monkeypatch.setattr(api, "update_template", lambda session, identifier, data: template)
    assert TestClient(api.app).put(
        "/api/message-templates/" + str(template.id), json={"body": "Другой текст"}
    ).status_code == 200

    monkeypatch.setattr(api, "update_template", lambda session, identifier, data: None)
    assert TestClient(api.app).put(
        "/api/message-templates/" + str(uuid4()), json={"body": "Другой текст"}
    ).status_code == 404

    monkeypatch.setattr(api, "delete_template", lambda session, identifier: True)
    assert TestClient(api.app).delete(
        "/api/message-templates/" + str(template.id)
    ).status_code == 204

    monkeypatch.setattr(api, "delete_template", lambda session, identifier: False)
    assert TestClient(api.app).delete(
        "/api/message-templates/" + str(uuid4())
    ).status_code == 404

    assert TestClient(api.app).post(
        "/api/message-templates", json={"name": "", "body": "Текст"}
    ).status_code == 422


def test_compose_endpoint_returns_text_and_links(monkeypatch):
    client_id = uuid4()
    monkeypatch.setattr(api, "compose_message", lambda session, cid, data: _composed())
    response = TestClient(api.app).post(
        f"/api/clients/{client_id}/compose-message",
        json={"template_id": str(uuid4()), "policy_id": str(uuid4())},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["template_name"] == "Продление полиса"
    assert payload["whatsapp_url"].startswith("https://wa.me/")
    assert payload["telegram_url"].startswith("https://t.me/")

    monkeypatch.setattr(api, "compose_message", lambda session, cid, data: None)
    assert TestClient(api.app).post(
        f"/api/clients/{client_id}/compose-message", json={"template_id": str(uuid4())}
    ).status_code == 404


def test_compose_message_renders_without_a_policy():
    request = ComposeMessageRequest(template_id=uuid4())
    client = SimpleNamespace(
        id=uuid4(), archived_at=None, client_type="person", last_name="Иванов",
        first_name="Иван", middle_name=None, organization_name=None, contacts=[],
    )
    session = SimpleNamespace(
        scalar=lambda statement: client,
        get=lambda model, identifier: _template(body="Здравствуйте, {{client_name}}!"),
    )
    result = service.compose_message(session, client.id, request)
    assert result is not None
    assert result.text == "Здравствуйте, Иванов Иван!"
    assert result.whatsapp_url is None
    assert result.telegram_url.startswith("tg://msg?text=")


def test_messages_api_logs_a_sent_message(monkeypatch):
    client_id = uuid4()
    monkeypatch.setattr(api, "log_sent_message", lambda session, cid, data: _sent(client_id=client_id))
    response = TestClient(api.app).post(
        f"/api/clients/{client_id}/messages",
        json={"channel": "whatsapp", "body": "Здравствуйте!"},
    )
    assert response.status_code == 201
    assert response.json()["channel_label"] == "WhatsApp"

    monkeypatch.setattr(api, "log_sent_message", lambda session, cid, data: None)
    assert TestClient(api.app).post(
        f"/api/clients/{client_id}/messages", json={"channel": "copy", "body": "Текст"}
    ).status_code == 404


def test_message_drawer_is_wired_on_the_client_card():
    page = (TEMPLATES / "client_360.html").read_text(encoding="utf-8")
    assert "data-message-open" in page and "data-message-drawer" in page
    assert "data-message-template" in page and "data-message-context" in page
    assert "client-message.js" in page
    assert "policy:{{ policy.id }}" in page and "request:{{ request.id }}" in page
    assert 'href="/settings/templates"' in page
    menu = (TEMPLATES / "data.html").read_text(encoding="utf-8")
    assert 'href="/settings/templates"' in menu
    script = (STATIC / "client-message.js").read_text(encoding="utf-8")
    assert "/compose-message" in script and "/messages" in script
    assert "wa.me" in script and "t.me" in script


def test_templates_migration_creates_tables_and_default_texts():
    migration = (ROOT / "alembic/versions/0037_message_templates.py").read_text(encoding="utf-8")
    assert 'revision = "0037_message_templates"' in migration
    assert 'down_revision = "0036_client_notes"' in migration
    assert "message_templates" in migration and "sent_messages" in migration
    assert "op.bulk_insert" in migration and "op.drop_table" in migration
    assert "Продление полиса" in migration


def test_client_display_name_shared_by_services():
    from auto_insurer.services.clients import client_display_name

    person = SimpleNamespace(client_type="person", last_name="Иванов", first_name="Иван",
                             middle_name=None, organization_name=None)
    company = SimpleNamespace(client_type="organization", last_name=None, first_name=None,
                              middle_name=None, organization_name="ООО «Ромашка»")
    assert client_display_name(person) == "Иванов Иван"
    assert client_display_name(company) == "ООО «Ромашка»"


def test_message_values_fill_policy_and_request_placeholders(monkeypatch):
    client = SimpleNamespace(
        client_type="person", last_name="Иванов", first_name="Иван", middle_name=None,
        organization_name=None,
        contacts=[
            SimpleNamespace(contact_type="phone", value="+79990000000"),
            SimpleNamespace(contact_type="whatsapp", value="89990000000"),
            SimpleNamespace(contact_type="telegram", value="@ivanov"),
        ],
    )
    policy = SimpleNamespace(
        insurer_name="Росгосстрах", product_name="ОСАГО", policy_number="XXX-1",
        premium_amount=Decimal("8450.50"), end_date=date(2026, 11, 29), vehicle_id=None,
    )
    request = SimpleNamespace(title="ОСАГО — Иванов")
    values = service.message_values(SimpleNamespace(get=lambda model, ident: None), client,
                                    policy=policy, request=request)
    assert values["client_name"] == "Иванов Иван"
    assert values["phone"] == "89990000000"
    assert values["insurer"] == "Росгосстрах"
    assert values["premium"] == "8 450,50 ₽"
    assert values["policy_end_date"] == "29.11.2026"
    assert values["request_title"] == "ОСАГО — Иванов"
