"""Integrations page: renders without a database, linked from every page, JS is safe."""
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
UI = {"X-CRM-Token": "test-token"}


def test_page_renders_and_loads_script():
    response = TestClient(api.app).get("/settings/integrations")
    assert response.status_code == 200
    assert "Интеграции" in response.text and "/static/integrations.js?v=" in response.text
    assert 'id="integrations-list"' in response.text


def test_every_page_links_to_integrations():
    for name in ("index.html", "clients.html", "pipeline.html", "integrations.html"):
        assert 'href="/settings/integrations"' in (WEB / "templates" / name).read_text(encoding="utf-8")


def test_script_never_renders_html_from_server_data_or_logs_keys():
    script = (WEB / "static/integrations.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script and "console.log" not in script
    assert "localStorage" not in script
    assert "type = 'password'" in script


def test_each_card_saves_to_its_own_provider():
    script = (WEB / "static/integrations.js").read_text(encoding="utf-8")
    assert "save(item.provider," in script and "querySelector('.integration-card')" not in script


def test_integration_widgets_are_two_columns_on_a_bounded_page():
    css = (WEB / "static/app.css").read_text(encoding="utf-8")
    assert ".integrations-page { max-width: 1180px; }" in css
    assert ".integrations-list { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr));" in css


def test_keyless_providers_get_no_key_field():
    script = (WEB / "static/integrations.js").read_text(encoding="utf-8")
    assert "item.needs_secret === false" in script


def test_pairing_code_is_created_on_click_and_never_logged():
    script = (WEB / "static/integrations.js").read_text(encoding="utf-8")
    assert "item.generated_secret" in script and "/token'" in script
    assert "field.readOnly = true" in script and "console." not in script


def test_token_route_only_serves_generated_providers():
    client = TestClient(api.app, headers=UI)
    assert client.post("/api/integrations/dadata/token").status_code == 400
    assert client.post("/api/integrations/no_such_provider/token").status_code == 404
