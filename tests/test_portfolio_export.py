"""Portfolio export: pure CSV builders and the ZIP wrapper (no database needed)."""
import io
import zipfile
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

from auto_insurer.models import Client, ClientContact, InsuranceRequest, IssuedPolicy, Vehicle
from auto_insurer.services.portfolio_export import (
    CLIENTS_HEADER,
    POLICIES_HEADER,
    REQUESTS_HEADER,
    build_clients_csv,
    build_policies_csv,
    build_portfolio_archive,
    build_portfolio_zip,
    build_requests_csv,
)


class _Scalars:
    def __init__(self, rows):
        self._rows = rows

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, mapping):
        self.mapping = mapping

    def scalars(self, statement):
        entity = statement.column_descriptions[0]["entity"]
        return _Scalars(self.mapping.get(entity, []))


def _rows(csv_text):
    return list(io.StringIO(csv_text.lstrip("\ufeff")))


def test_clients_csv_translates_types_and_joins_passport():
    csv_text = build_clients_csv([
        {
            "name": "Иванов Иван Петрович",
            "client_type": "person",
            "birth_date": date(1990, 5, 17),
            "phone": "+79123456789",
            "email": "ivanov@example.ru",
            "passport_series": "4512",
            "passport_number": "345678",
            "passport_issued_by": "ОВД района",
            "passport_department_code": "770-001",
            "comment": "",
            "created_at": datetime(2026, 11, 14, 9, 0, tzinfo=UTC),
        }
    ])
    assert csv_text.startswith("\ufeff")
    lines = csv_text.lstrip("\ufeff").split("\r\n")
    assert lines[0] == ";".join(CLIENTS_HEADER)
    cells = lines[1].split(";")
    assert cells[0] == "Иванов Иван Петрович"
    assert cells[1] == "Физическое лицо"
    assert cells[2] == "17.05.1990"
    assert cells[5] == "4512 345678"
    assert cells[9] == "14.11.2026"


def test_policies_csv_uses_russian_decimal_comma_and_statuses():
    rows = [{
        "client_name": "Иванов Иван Петрович",
        "insurer_name": "Росгосстрах",
        "product_name": "ОСАГО",
        "policy_number": "XXX 0123456789",
        "status": "issued",
        "payment_status": "unpaid",
        "premium_amount": Decimal("8450.50"),
        "issued_at": date(2026, 11, 20),
        "start_date": date(2026, 12, 1),
        "end_date": date(2027, 11, 30),
        "vehicle": {"make": "Toyota", "model": "Camry", "year": 2018,
                    "registration_number": "А123ВС77"},
        "notes": "Ждём номер",
    }]
    lines = build_policies_csv(rows).lstrip("\ufeff").split("\r\n")
    assert lines[0] == ";".join(POLICIES_HEADER)
    cells = lines[1].split(";")
    assert cells[4] == "Выдан"
    assert cells[5] == "Не оплачен"
    assert cells[6] == "8450,50"
    assert cells[10] == "Toyota Camry, 2018 · А123ВС77"


def test_requests_csv_translates_status_type_and_source():
    rows = [{
        "client_name": "Петрова Мария Сергеевна",
        "title": "ОСАГО — Петрова",
        "insurance_type": "osago",
        "status": "awaiting_decision",
        "source": "telegram",
        "start_date": date(2026, 12, 1),
        "end_date": None,
        "created_at": datetime(2026, 11, 14, 10, 30, tzinfo=UTC),
    }]
    lines = build_requests_csv(rows).lstrip("\ufeff").split("\r\n")
    assert lines[0] == ";".join(REQUESTS_HEADER)
    cells = lines[1].split(";")
    assert cells[0] == "Петрова Мария Сергеевна"
    assert cells[2] == "ОСАГО"
    assert cells[3] == "Ожидание решения"
    assert cells[4] == "Telegram"
    assert cells[5] == "01.12.2026"
    assert cells[6] == ""
    assert cells[7] == "14.11.2026"


def test_a_cell_starting_like_a_formula_is_neutralised():
    csv_text = build_requests_csv([{"title": "=Hyperlink(\"http://x\")"}])
    assert "'=Hyperlink" in csv_text
    csv_text = build_policies_csv([{"notes": "+cmd|' /C calc'!A0"}])
    assert "'+cmd" in csv_text


def test_a_phone_number_is_not_mistaken_for_a_formula():
    csv_text = build_clients_csv([{"name": "Иванов", "phone": "+79123456789"}])
    cells = csv_text.lstrip("\ufeff").split("\r\n")[1].split(";")
    assert cells[3] == "+79123456789"


def test_a_vehicle_without_plate_has_no_separator():
    csv_text = build_policies_csv([{"vehicle": {"make": "Kia", "model": "Rio", "year": None}}])
    cells = csv_text.lstrip("\ufeff").split("\r\n")[1].split(";")
    assert cells[10] == "Kia Rio"


def test_archive_contains_three_csv_files_and_a_readme():
    data = build_portfolio_archive([], [], [])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = sorted(archive.namelist())
        assert names == ["README.txt", "clients.csv", "policies.csv", "requests.csv"]
        for name in ("clients.csv", "policies.csv", "requests.csv"):
            content = archive.read(name).decode("utf-8")
            assert content.startswith("\ufeff")
        assert "clients.csv" in archive.read("README.txt").decode("utf-8")


def test_portfolio_zip_reads_a_session():
    client_id = uuid4()
    vehicle_id = uuid4()
    session = FakeSession({
        Client: [SimpleNamespace(
            id=client_id, last_name="Иванов", first_name="Иван", middle_name="Петрович",
            organization_name=None, client_type="person", birth_date=date(1990, 5, 17),
            passport_series="4512", passport_number="345678", passport_issued_by=None,
            passport_department_code=None, comment=None,
            created_at=datetime(2026, 11, 14, tzinfo=UTC),
        )],
        ClientContact: [
            SimpleNamespace(client_id=client_id, contact_type="phone", value="+79123456789",
                            is_primary=False, created_at=None),
            SimpleNamespace(client_id=client_id, contact_type="phone", value="+79990000000",
                            is_primary=True, created_at=None),
            SimpleNamespace(client_id=client_id, contact_type="email", value="ivanov@example.ru",
                            is_primary=True, created_at=None),
        ],
        Vehicle: [SimpleNamespace(id=vehicle_id, make="Toyota", model="Camry", year=2018,
                                  registration_number="А123ВС77")],
        IssuedPolicy: [SimpleNamespace(
            client_id=client_id, vehicle_id=vehicle_id, insurer_name="Росгосстрах",
            product_name="ОСАГО", policy_number="XXX 0123456789", status="issued",
            payment_status="paid", premium_amount=Decimal("8450.50"),
            issued_at=date(2026, 11, 20), start_date=date(2026, 12, 1),
            end_date=date(2027, 11, 30), notes=None,
        )],
        InsuranceRequest: [SimpleNamespace(
            client_id=client_id, title="ОСАГО — Иванов", insurance_type="osago",
            status="issued", source="manual", start_date=date(2026, 12, 1), end_date=None,
            created_at=datetime(2026, 11, 14, tzinfo=UTC),
        )],
    })
    with zipfile.ZipFile(io.BytesIO(build_portfolio_zip(session))) as archive:
        clients = archive.read("clients.csv").decode("utf-8")
        policies = archive.read("policies.csv").decode("utf-8")
        requests = archive.read("requests.csv").decode("utf-8")
    assert "Иванов Иван Петрович" in clients
    assert "+79990000000" in clients and "+79123456789" not in clients
    assert "ivanov@example.ru" in clients
    assert "8450,50" in policies and "Toyota Camry, 2018 · А123ВС77" in policies
    assert "Ожидание решения" not in requests and "Выпущено" in requests
