from auto_insurer.models import Client
from auto_insurer.schemas import ClientCreate


def test_client_supports_passport_details():
    client = ClientCreate(
        last_name="Иванов",
        first_name="Иван",
        passport_series="1234",
        passport_number="567890",
        passport_issued_by="ОВД района",
        passport_department_code="770-001",
    )
    assert client.passport_series == "1234"
    assert client.passport_number == "567890"
    assert client.passport_issued_by == "ОВД района"
    assert client.passport_department_code == "770-001"
    assert "passport_series" in Client.__table__.columns
    assert "passport_number" in Client.__table__.columns
    assert "passport_issue_date" in Client.__table__.columns
    assert "passport_issued_by" in Client.__table__.columns
    assert "passport_department_code" in Client.__table__.columns
