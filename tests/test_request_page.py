"""A request opens on its own page: no client tab and no client card behind it."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient

from auto_insurer import api, web

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/auto_insurer/web/static/request-ui.js"


def test_request_page_renders_only_the_request(monkeypatch):
    request_id = uuid4()
    monkeypatch.setattr(
        web, "get_request",
        lambda session, identifier: SimpleNamespace(
            id=identifier, title="ОСАГО — Иванов", status="underwriting"
        ),
    )
    response = TestClient(api.app).get(f"/requests/{request_id}")
    assert response.status_code == 200
    body = response.text
    assert "Карточка заявки" in body and "ОСАГО — Иванов" in body
    assert 'id="request-modal"' in body
    assert 'data-request-page="1"' in body
    assert f"openRequestEditor('{request_id}')" in body
    assert "request-ui.js" in body
    assert "client-modal" not in body  # no client card behind the request
    assert "Клиенты" in body  # navigation is still available


def test_unknown_request_page_returns_404(monkeypatch):
    monkeypatch.setattr(web, "get_request", lambda session, identifier: None)
    assert TestClient(api.app).get(f"/requests/{uuid4()}").status_code == 404


def test_closing_a_standalone_request_returns_to_the_previous_page():
    script = SCRIPT.read_text(encoding="utf-8")
    assert "window.openRequestEditor = openRequestEditor" in script
    assert "document.body.dataset.requestPage === '1'" in script
    assert "history.back()" in script
    # Old ?open=&request= links no longer open the client card behind the request.
    block = script[script.index("const requestToOpen"):]
    assert "await openRequestEditor(requestToOpen)" in block
    assert "window.openClient" not in block


def test_dashboard_and_directory_links_point_to_the_request_page():
    index = (ROOT / "src/auto_insurer/web/templates/index.html").read_text(encoding="utf-8")
    assert 'href="/requests/{{ task.request_id }}"' in index
    assert 'href="/requests/{{ item.request_id }}"' in index
    pipeline = (ROOT / "src/auto_insurer/web/static/pipeline.js").read_text(encoding="utf-8")
    assert "'/requests/'+encodeURIComponent(item.id)" in pipeline


def test_client_card_opens_a_prefilled_request():
    card = (ROOT / "src/auto_insurer/web/templates/client_360.html").read_text(encoding="utf-8")
    assert 'href="/clients?newRequest=1&clientId={{ overview.client.id }}"' in card
    script = SCRIPT.read_text(encoding="utf-8")
    assert "params.get('newRequest') === '1'" in script and "params.get('clientId')" in script
    assert "prepareNewRequestForClient" in script
    assert "addDriverRow({client_id: currentClientId, role: 'driver'})" in script
    assert "syncInsuranceContactsFromPolicyholder(true)" in script
    assert "currentVehicles.length === 1" in script  # the only car is preselected


def test_request_form_offers_other_insurance_types():
    page = (ROOT / "src/auto_insurer/web/templates/request_modal.html").read_text(encoding="utf-8")
    for value in ("osago", "kasko", "mortgage", "accident", "travel", "property", "dms", "other"):
        assert f'<option value="{value}"' in page, value
    assert '<option value="ifl"' not in page and '<option value="vzr"' not in page
    script = SCRIPT.read_text(encoding="utf-8")
    assert "function syncInsuranceType" in script
    assert "insuranceType === 'osago'" in script
    assert "insurance_type: insuranceType" in script
    assert "request-terms-title" in script and "form.elements.title.placeholder" in script
