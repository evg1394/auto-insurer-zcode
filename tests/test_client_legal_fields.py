"""ФЛ/ЮЛ card: model fields, validation, migration and the form wiring."""
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import ValidationError

from auto_insurer.models import Client
from auto_insurer.schemas import ClientCreate, ClientRead, ClientRelationshipCreate

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"

def test_organization_requires_name_form_and_ten_digit_inn():
    with pytest.raises(ValidationError):
        ClientCreate(client_type="organization")
    with pytest.raises(ValidationError):
        ClientCreate(client_type="organization", organization_name="Ромашка", legal_form="ООО")
    client = ClientCreate(
        client_type="organization", organization_name=" ООО «Ромашка» ",
        legal_form="ООО", tax_id="7701234567", snils="123-456-789 00",
    )
    assert client.organization_name == "ООО «Ромашка»"
    assert client.tax_id == "7701234567"
    assert client.snils is None and client.is_sole_proprietor is False

def test_sole_proprietor_needs_a_twelve_digit_inn():
    with pytest.raises(ValidationError):
        ClientCreate(client_type="person", last_name="Иванов", is_sole_proprietor=True)
    client = ClientCreate(
        client_type="person", last_name="Иванов", is_sole_proprietor=True,
        tax_id="770123456789",
    )
    assert client.tax_id == "770123456789"
    assert client.legal_form is None

def test_snils_is_normalized_and_checked():
    client = ClientCreate(client_type="person", last_name="Иванов", snils="123456789 00")
    assert client.snils == "123-456-789 00"
    with pytest.raises(ValidationError):
        ClientCreate(client_type="person", last_name="Иванов", snils="123")

def test_read_schema_and_model_expose_the_new_fields():
    assert {"legal_form", "is_sole_proprietor", "snils"} <= set(ClientRead.model_fields)
    assert {"legal_form", "is_sole_proprietor", "snils"} <= set(Client.__table__.columns.keys())

def test_a_driver_relationship_is_allowed():
    relationship = ClientRelationshipCreate(
        related_client_id=uuid4(), relationship_type="driver"
    )
    assert relationship.relationship_type == "driver"

def test_client_form_has_person_and_organization_modes():
    page = (WEB / "templates" / "clients.html").read_text(encoding="utf-8")
    for needle in (
        'name="client_type" value="person"', 'name="client_type" value="organization"',
        'id="client-person-fields"', 'id="client-org-fields"',
        'name="legal_form"', 'name="organization_name"', 'name="tax_id"',
        'name="snils"', 'name="is_sole_proprietor"', 'id="client-tax-wrap"',
    ):
        assert needle in page, needle
    script = (WEB / "static" / "app.js").read_text(encoding="utf-8")
    for needle in ("function applyClientType", "function isOrganization", "is_sole_proprietor"):
        assert needle in script, needle

def test_driver_license_country_starts_as_readonly_russia():
    page = (WEB / "templates" / "clients.html").read_text(encoding="utf-8")
    assert 'id="driver-license-country" maxlength="100" placeholder="Россия" readonly' in page
    assert 'id="driver-license-country-suggestions"' in page
    assert '<option value="driver">Водитель</option>' in page
    script = (WEB / "static" / "app.js").read_text(encoding="utf-8")
    assert "function syncDriverLicenseCountry" in script
    assert "countryInput.readOnly = !foreign" in script
    assert "countryInput.value = 'Россия'" in script
    assert "/api/integrations/dadata/country" in script

def test_an_organization_request_uses_its_linked_drivers():
    script = (WEB / "static" / "request-ui.js").read_text(encoding="utf-8")
    assert "['organization', 'company'].includes(client.client_type)" in script
    assert "item.relationship_type === 'driver'" in script
    assert "addDriverRow({ client_id: driver.related_client_id })" in script
    assert "driverAdmission.value = 'unlimited'" in script

def test_driver_license_editor_layout_has_spacing_and_no_empty_boxes():
    page = (WEB / "templates" / "clients.html").read_text(encoding="utf-8")
    assert '<div class="form-grid two-columns"><label>A<input id="driver-license-cat-a"' in page
    assert "four-columns" not in page
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".relationship-candidates[hidden] { display: none; }" in css
    assert ".form-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 14px; }" in css
