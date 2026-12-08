"""Recognition inside the client card: the block, the script and the save scenario."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from auto_insurer import api
from auto_insurer.db import Base
from auto_insurer.schemas import ClientCreate, ClientUpdate
from auto_insurer.services.clients import create_client, get_client, update_client

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def test_client_card_has_the_recognition_block():
    page = (WEB / "templates" / "client_360.html").read_text(encoding="utf-8")
    assert "data-client-ocr" in page
    assert "data-ocr-file" in page and "data-ocr-run" in page
    assert "data-ocr-actions" in page and "data-ocr-details" in page
    assert "path='/client-ocr.js'" in page
    # the result panels live inside the block, or the script finds nothing to fill
    start = page.index("<div data-client-ocr")
    end = page.index("</details>", start)
    assert "data-ocr-message" in page[start:end]
    assert "data-ocr-summary" in page[start:end]


def test_script_writes_into_the_crm_and_not_only_copies():
    script = (WEB / "static" / "client-ocr.js").read_text(encoding="utf-8")
    assert "Записать паспорт в карточку" in script
    assert "Добавить ВУ клиенту" in script
    assert "Добавить как документ + скан" in script
    assert "/driver-licenses`" in script or "/driver-licenses" in script
    assert "documents/${documentId}/file" in script  # the scan goes with the document
    assert "innerHTML" not in script
    assert "window.alert" not in script


def test_driver_licence_write_splits_series_and_sends_category_dates():
    script = (WEB / "static" / "client-ocr.js").read_text(encoding="utf-8")
    assert "raw.length === 10" in script
    assert "raw.slice(0, 4)" in script and "raw.slice(4)" in script
    assert "category_dates" in script and "experience_start_date" in script
    assert "['A', 'B', 'C', 'D']" in script


def test_recognition_merges_the_front_and_back_of_a_licence():
    script = (WEB / "static" / "client-ocr.js").read_text(encoding="utf-8")
    assert "shouldMergeLicense" in script and "mergeLicenseResults" in script
    assert "Лицевая и обратная стороны объединены" in script


def test_ocr_assets_have_a_fresh_cache_version():
    card = (WEB / "templates" / "client_360.html").read_text(encoding="utf-8")
    documents = (WEB / "templates" / "documents.html").read_text(encoding="utf-8")
    assert "client-ocr.js') }}?v=20261202-5" in card
    assert "ocr.js') }}?v=20261202-4" in documents
    assert "category_dates" in (WEB / "static" / "ocr.js").read_text(encoding="utf-8")


def test_documents_page_keeps_the_result_between_visits():
    script = (WEB / "static" / "ocr.js").read_text(encoding="utf-8")
    assert "auto-insurer-ocr-result" in script
    assert "sessionStorage.setItem" in script and "sessionStorage.getItem" in script


@pytest.fixture()
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"check_{uuid4().hex[:8]}"
    admin = create_engine(url)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.commit()
    engine = create_engine(f"{url}?options=-csearch_path%3D{schema}")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.commit()
        admin.dispose()


def test_passport_save_keeps_contacts_and_comment(database):
    """The card sends the client back as read, plus the recognised fields: nothing else may be lost."""
    factory = database
    with factory() as session:
        client = create_client(
            session,
            ClientCreate(
                client_type="person",
                last_name="Тестов",
                first_name="Тест",
                comment="позвонить вечером",
                contacts=[{"contact_type": "phone", "value": "+79001234567", "is_primary": True}],
            ),
        )
        current = get_client(session, client.id)
        as_read = {
            "client_type": current.client_type,
            "last_name": current.last_name,
            "first_name": current.first_name,
            "middle_name": current.middle_name,
            "birth_date": current.birth_date,
            "gender": current.gender,
            "passport_series": current.passport_series,
            "passport_number": current.passport_number,
            "passport_issue_date": current.passport_issue_date,
            "passport_issued_by": current.passport_issued_by,
            "passport_department_code": current.passport_department_code,
            "is_nonresident": current.is_nonresident,
            "organization_name": current.organization_name,
            "tax_id": current.tax_id,
            "comment": current.comment,
            "contacts": [
                {
                    "contact_type": contact.contact_type, "value": contact.value,
                    "purpose": contact.purpose, "is_primary": contact.is_primary,
                    "comment": contact.comment,
                }
                for contact in current.contacts
            ],
        }
        as_read.update({
            "last_name": "ГРОМОВ", "first_name": "ЕВГЕНИЙ", "middle_name": "ЕВГЕНЬЕВИЧ",
            "birth_date": "1975-03-10", "gender": "male",
            "passport_series": "4619", "passport_number": "628997",
            "passport_issue_date": "2020-04-02",
            "passport_issued_by": "ГУ МВД РОССИИ ПО МОСКОВСКОЙ ОБЛАСТИ",
            "passport_department_code": "500-084",
        })
        updated = update_client(session, client.id, ClientUpdate(**as_read))

    assert updated is not None
    assert updated.last_name == "ГРОМОВ" and updated.passport_number == "628997"
    assert updated.comment == "позвонить вечером"
    assert [contact.value for contact in updated.contacts] == ["+79001234567"]


def test_ocr_endpoint_is_reachable_for_the_card():
    """The card posts the raw file; the route must not sit behind the automation token."""
    client = TestClient(api.app)
    response = client.post("/api/ocr/document", content=b"not an image")
    assert response.status_code in (400, 503)  # never 401
