"""Real SQLite search: Cyrillic case folding, vehicles and policy vehicle links."""
from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from auto_insurer.db import Base, _make_engine
from auto_insurer.models import (
    Client,
    ClientContact,
    ClientVehicleLink,
    InsuranceRequest,
    InsuredObject,
    IssuedPolicy,
    RequestObject,
    RequestParticipant,
    Vehicle,
)
from auto_insurer.schemas import IssuedPolicyCreate
from auto_insurer.services.clients import find_phone_matches, search_clients
from auto_insurer.services.issued_policies import create_issued_policy
from auto_insurer.services.policy_directory import PolicyFilter, policy_directory
from auto_insurer.services.search import search_everything
from auto_insurer.services.task_directory import TaskFilter, task_directory
from auto_insurer.services.vehicles import search_vehicles


def _database(tmp_path):
    engine = _make_engine(f"sqlite:///{tmp_path / 'search.db'}")
    Base.metadata.create_all(engine)
    return engine


def _seed(session):
    client = Client(id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван")
    driver = Client(id=uuid4(), client_type="person", last_name="Петров", first_name="Сергей")
    vehicle = Vehicle(
        id=uuid4(), make="Мазда", model="CX-5", registration_number="А123ВС 77",
        vin="VIN12345678901234",
    )
    session.add_all(
        [
            client,
            driver,
            vehicle,
            ClientContact(
                id=uuid4(), client_id=client.id, contact_type="phone",
                value="+7 912 345-67-89", purpose="insurance", is_primary=True,
            ),
            ClientContact(
                id=uuid4(), client_id=client.id, contact_type="email",
                value="ivanov@example.ru", purpose="communication",
            ),
            ClientVehicleLink(id=uuid4(), client_id=client.id, vehicle_id=vehicle.id),
        ]
    )
    session.flush()
    request = InsuranceRequest(
        id=uuid4(), client_id=client.id, insurance_type="osago", status="calculating",
        title="ОСАГО — Иванов", start_date=date(2026, 11, 20), end_date=date(2027, 11, 19),
    )
    session.add(request)
    session.flush()
    insured = InsuredObject(id=uuid4(), object_type="vehicle", name="Мазда CX-5", vehicle_id=vehicle.id)
    policy = IssuedPolicy(
        id=uuid4(), request_id=request.id, client_id=client.id, vehicle_id=vehicle.id,
        insurer_name="Росгосстрах", product_name="ОСАГО", policy_number="XXX 0123456789",
        status="issued", payment_status="paid", premium_amount=Decimal(5000),
        issued_at=date(2026, 11, 18), start_date=date(2026, 11, 20), end_date=date(2027, 11, 19),
    )
    session.add_all(
        [
            insured,
            RequestObject(request_id=request.id, insured_object_id=insured.id, role="main"),
            RequestParticipant(request_id=request.id, client_id=driver.id, role="driver"),
            policy,
        ]
    )
    session.commit()
    return client, vehicle, request


def test_sqlite_search_finds_cyrillic_case_insensitively_and_by_vehicle(tmp_path):
    engine = _database(tmp_path)
    with Session(engine) as session:
        client, _vehicle, _request = _seed(session)

        found = search_clients(session, "иванов")
        assert found and found[0].id == client.id
        assert found[0].name == "Иванов Иван"

        assert search_clients(session, "ivanov@")[0].match_type == "E-mail"
        assert [match.id for match in find_phone_matches(session, "9123456789")] == [client.id]

        vehicles = search_vehicles(session, "мазда")
        assert len(vehicles) == 1 and vehicles[0].title.startswith("Мазда")
        assert search_vehicles(session, "а123вс")
        assert search_vehicles(session, "vin123")

        kinds = {(item.kind, item.title) for item in search_everything(session, "мазда")}
        assert ("request", "ОСАГО — Иванов") in kinds
        assert ("policy", "Росгосстрах · ОСАГО") in kinds
        assert any(item.kind == "request" for item in search_everything(session, "петров"))
        assert any(item.kind == "request" for item in search_everything(session, "мазда"))


def test_policy_directory_and_policy_results_search_by_vehicle(tmp_path):
    engine = _database(tmp_path)
    with Session(engine) as session:
        _seed(session)
        directory = policy_directory(session, PolicyFilter(q="мазда"))
        assert directory.rows and directory.rows[0].vehicle_name
        assert policy_directory(session, PolicyFilter(q="а123вс")).rows
        assert policy_directory(session, PolicyFilter(q="иванов")).rows
        by_plate = search_everything(session, "а123вс")
        assert any(item.kind == "policy" and item.match_type == "Автомобиль" for item in by_plate)


def test_new_request_policy_gets_the_request_vehicle(tmp_path):
    engine = _database(tmp_path)
    with Session(engine) as session:
        client, _vehicle, _request = _seed(session)
        request = InsuranceRequest(
            id=uuid4(), client_id=client.id, insurance_type="kasko", status="calculating",
            title="КАСКО — Иванов", start_date=date(2026, 12, 1), end_date=date(2027, 11, 30),
        )
        second_vehicle = Vehicle(
            id=uuid4(), make="Тойота", model="Camry", registration_number="В456ОР 77",
            vin="VIN99999999999999",
        )
        insured = InsuredObject(
            id=uuid4(), object_type="vehicle", name="Тойота Camry", vehicle_id=second_vehicle.id
        )
        session.add_all([request, second_vehicle, insured])
        session.flush()
        session.add(RequestObject(request_id=request.id, insured_object_id=insured.id, role="main"))
        session.commit()

        created = create_issued_policy(
            session,
            request.id,
            IssuedPolicyCreate(
                insurer_name="АльфаСтрахование",
                product_name="КАСКО",
                policy_number="YYY 9876543210",
                payment_status="paid",
                premium_amount=Decimal(30000),
                issued_at=date(2026, 11, 18),
                start_date=date(2026, 12, 1),
                end_date=date(2027, 11, 30),
            ),
        )
        assert created is not None
        assert created.vehicle_id == second_vehicle.id


def test_task_search_finds_a_policy_task_by_vehicle_participant_and_type(tmp_path):
    engine = _database(tmp_path)
    with Session(engine) as session:
        _seed(session)
        for query in ("мазда", "петров", "осаго"):
            directory = task_directory(
                session, TaskFilter(q=query), today=date(2026, 11, 18)
            )
            assert any(row.is_policy for row in directory.rows), query
