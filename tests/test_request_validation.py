from datetime import date
from uuid import uuid4

import pytest
from pydantic import ValidationError

from auto_insurer.schemas import (
    InsuranceRequestCreate,
    InsuranceRequestUpdate,
    RequestObjectCreate,
    RequestParticipantCreate,
)


def test_osago_request_accepts_basic_data():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        start_date=date(2026, 11, 1),
        source="telegram",
    )
    assert request.insurance_type == "osago"
    assert request.source == "telegram"


def test_request_allows_open_ended_dates():
    request = InsuranceRequestCreate(insurance_type="kasko")
    assert request.start_date is None
    assert request.end_date is None


def test_request_rejects_reversed_dates():
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="mortgage",
            start_date=date(2026, 11, 10),
            end_date=date(2026, 11, 1),
        )


@pytest.mark.parametrize("insurance_type", ["osago", "kasko", "mortgage", "accident", "travel", "property", "dms", "ifl", "vzr", "other"])
def test_request_accepts_supported_insurance_types(insurance_type):
    request = InsuranceRequestCreate(insurance_type=insurance_type)
    assert request.insurance_type == insurance_type


def test_request_rejects_unknown_insurance_type():
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(insurance_type="life")


@pytest.mark.parametrize("source", ["telegram", "max", "whatsapp", "phone", "email", "manual", "renewal", "other"])
def test_request_accepts_supported_sources(source):
    request = InsuranceRequestCreate(insurance_type="osago", source=source)
    assert request.source == source


def test_request_update_validates_status():
    request = InsuranceRequestUpdate(insurance_type="osago", status="awaiting_decision")
    assert request.status == "awaiting_decision"


def test_request_update_rejects_unknown_status():
    with pytest.raises(ValidationError):
        InsuranceRequestUpdate(insurance_type="osago", status="draft")


@pytest.mark.parametrize(
    "role",
    ["owner", "policyholder", "driver", "insured", "beneficiary", "borrower", "co_borrower", "other"],
)
def test_request_participant_accepts_supported_roles(role):
    participant = RequestParticipantCreate(client_id=uuid4(), role=role)
    assert participant.role == role


def test_request_participant_supports_role_specific_json():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={"license_series": "77AA", "experience_years": 12},
        is_primary=True,
    )
    assert participant.role_data_json["license_series"] == "77AA"
    assert participant.is_primary is True


def test_request_participant_rejects_unknown_role():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(client_id=uuid4(), role="vehicle")


def test_request_object_requires_vehicle_reference():
    vehicle_id = uuid4()
    obj = RequestObjectCreate(vehicle_id=vehicle_id)
    assert obj.vehicle_id == vehicle_id
    assert obj.role == "main"
