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
    assert request.product_data_json == {
        "driver_admission": "limited",
        "usage_purpose": "personal",
        "usage_period_months": 12,
    }


def test_osago_product_data_is_normalized():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={
            "driver_admission": "unlimited",
            "usage_purpose": "taxi",
            "usage_period_months": 6,
        },
    )
    assert request.product_data_json["driver_admission"] == "unlimited"
    assert "usage_territory" not in request.product_data_json


def test_osago_product_data_rejects_invalid_values():
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={"usage_period_months": 2},
        )
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={"usage_period_months": 10},
        )
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={"usage_period_months": 11},
        )


def test_osago_ten_or_more_months_is_stored_as_full_year():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={"usage_period_months": 12},
    )
    assert request.product_data_json["usage_period_months"] == 12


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
        role_data_json={
            "license_series": "77 00",
            "license_number": "123 456",
            "license_issue_date": "2018-05-12",
            "category_experience_start_dates": {
                "A": "2012-04-01",
                "B": "2014-09-15",
                "C": "2018-02-10",
            },
            "application_experience_start_date": "1900-01-01",
        },
        is_primary=True,
    )
    assert participant.role_data_json == {
        "license_series": "7700",
        "license_number": "123456",
        "license_issue_date": "2018-05-12",
        "category_experience_start_dates": {
            "A": "2012-04-01",
            "B": "2014-09-15",
            "C": "2018-02-10",
        },
    }
    assert participant.is_primary is True


def test_driver_license_requires_license_series_and_number_when_data_is_entered():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(
            client_id=uuid4(),
            role="driver",
            role_data_json={
                "license_series": "7700",
            },
        )


def test_driver_license_requires_at_least_one_category_experience_date():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(
            client_id=uuid4(),
            role="driver",
            role_data_json={
                "license_series": "7700",
                "license_number": "123456",
                "license_issue_date": "2018-05-12",
            },
        )


def test_driver_license_ignores_manual_application_experience_field():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "7700",
            "license_number": "123456",
            "category_experience_start_dates": {"B": "2012-04-01"},
            "application_experience_start_date": "1900-01-01",
        },
    )
    assert "application_experience_start_date" not in participant.role_data_json


def test_driver_license_rejects_unknown_experience_category():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(
            client_id=uuid4(),
            role="driver",
            role_data_json={
                "license_series": "7700",
                "license_number": "123456",
                "license_issue_date": "2018-05-12",
                "category_experience_start_dates": {"E": "2020-01-01"},
            },
        )


def test_request_participant_rejects_unknown_role():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(client_id=uuid4(), role="vehicle")


def test_request_object_requires_vehicle_reference():
    vehicle_id = uuid4()
    obj = RequestObjectCreate(vehicle_id=vehicle_id)
    assert obj.vehicle_id == vehicle_id
    assert obj.role == "main"
