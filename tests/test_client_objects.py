"""Non-vehicle insured objects: schema, service, migration and card wiring."""
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from pydantic import ValidationError

from auto_insurer.schemas import ClientObjectCreate, ClientObjectRead
from auto_insurer.services import client_objects

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"

class _Session:
    def __init__(self, client=None, rows=None):
        self.client = client
        self.rows = rows or []
        self.added = []
        self.deleted = []
        self.committed = 0

    def get(self, model, key):
        return self.client

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.rows)

    def scalar(self, statement):
        return self.rows[0] if self.rows else None

    def add(self, obj):
        self.added.append(obj)

    def delete(self, obj):
        self.deleted.append(obj)

    def commit(self):
        self.committed += 1

    def refresh(self, obj):
        pass

def test_object_schema_validates_type_and_numbers():
    with pytest.raises(ValidationError):
        ClientObjectCreate(object_type="garage")
    obj = ClientObjectCreate(
        object_type="apartment", area="54.5", market_value="6500000",
        address="Уфа, Ленина 1", cadastral_number="02:55:010101:1",
    )
    assert obj.object_type == "apartment" and obj.area == 54.5
    assert "id" in ClientObjectRead.model_fields

def test_service_creates_and_lists_objects():
    client = SimpleNamespace(id=uuid4())
    session = _Session(client=client)
    created = client_objects.create_client_object(
        session, client.id, ClientObjectCreate(object_type="house", address="Уфа")
    )
    assert created is not None and session.added and session.committed == 1
    session.rows = [created]
    assert client_objects.list_client_objects(session, client.id) == [created]

def test_client_card_lists_objects_and_has_an_editor():
    page = (WEB / "templates" / "client_360.html").read_text(encoding="utf-8")
    assert "overview.objects" in page and "data-object-add" in page
    assert "data-edit-object" in page
    script = (WEB / "static" / "client-blocks.js").read_text(encoding="utf-8")
    for needle in ("function objectHtml", "saveObject", "data-edit-object", "object: 'Объект страхования'"):
        assert needle in script, needle
    assert 'ClientObject' in (ROOT / "src/auto_insurer/models.py").read_text(encoding="utf-8")

def test_request_form_has_kasko_mortgage_vzr_ns_property_fields_and_banks():
    page = (WEB / "templates" / "request_modal.html").read_text(encoding="utf-8")
    for identifier in (
        "request-kasko-fields", "request-kasko-mileage", "request-kasko-credit",
        "request-kasko-bank", "request-mortgage-fields", "request-mortgage-bank",
        "request-mortgage-end", "request-mortgage-days", "request-vzr-fields",
        "request-ns-fields", "request-property-fields",
    ):
        assert f'id="{identifier}"' in page, identifier
    script = (WEB / "static" / "request-ui.js").read_text(encoding="utf-8")
    assert "syncMortgageTerm" in script and "loan_term_days" in script
    assert "rate_without_insurance" in script and "insured_sum" in script
