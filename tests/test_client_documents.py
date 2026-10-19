from datetime import date
from uuid import uuid4

import pytest

from auto_insurer.models import Client, ClientDocument
from auto_insurer.schemas import ClientDocumentCreate


def test_client_document_schema_normalizes_metadata_and_supports_history():
    document = ClientDocumentCreate(
        document_type="insurance_policy",
        title="  Старый полис ОСАГО  ",
        series="  XXX ",
        number=" 12345 ",
        issue_date=date(2025, 1, 1),
        is_current=False,
    )
    assert document.title == "Старый полис ОСАГО"
    assert document.series == "XXX"
    assert document.number == "12345"
    assert document.is_current is False


def test_vehicle_documents_require_vehicle_link_identifier():
    with pytest.raises(ValueError, match="связать с автомобилем"):
        ClientDocumentCreate(
            document_type="vehicle_registration_certificate",
            title="СТС",
        )


def test_passport_is_not_part_of_reusable_document_registry_and_driver_license_is_separate():
    with pytest.raises(ValueError):
        ClientDocumentCreate(document_type="passport", title="Паспорт")
    with pytest.raises(ValueError):
        ClientDocumentCreate(document_type="driver_license", title="Водительское удостоверение")


def test_client_document_model_supports_vehicle_documents():
    client = Client(last_name="Иванов", first_name="Иван")
    vehicle_id = uuid4()
    sts = ClientDocument(
        client=client, vehicle_id=vehicle_id,
        document_type="vehicle_registration_certificate", title="СТС",
        series="9911", number="123456", is_current=True,
    )
    assert sts.client is client
    assert sts.vehicle_id == vehicle_id
    assert "client_documents" in ClientDocument.metadata.tables
