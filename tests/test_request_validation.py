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
        "registration_country": "russia",
        "trailer": False,
        "registration_or_inspection": False,
        "usage_period": "10_plus",
        "insurance_phone": None,
        "insurance_email": None,
    }


def test_osago_product_data_is_normalized():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={
            "driver_admission": "unlimited",
            "usage_purpose": "taxi",
            "registration_country": "russia",
            "usage_period": "6",
        },
    )
    assert request.product_data_json["driver_admission"] == "unlimited"
    assert request.product_data_json["usage_period"] == "6"
    assert request.product_data_json["registration_country"] == "russia"
    assert "usage_territory" not in request.product_data_json
    assert "usage_period_months" not in request.product_data_json


def test_osago_product_data_rejects_invalid_values():
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={"usage_period": "2"},
        )
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={"usage_period": "11"},
        )
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={
                "registration_country": "russia",
                "usage_period": "12",
            },
        )


def test_osago_russia_supports_ten_or_more_months():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={"usage_period": "10_plus"},
    )
    assert request.product_data_json["usage_period"] == "10_plus"


def test_osago_other_country_supports_short_and_exact_long_periods():
    short = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={
            "registration_country": "other",
            "usage_period": "5_15_days",
        },
    )
    long = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={
            "registration_country": "other",
            "usage_period": "12",
        },
    )
    assert short.product_data_json["usage_period"] == "5_15_days"
    assert long.product_data_json["usage_period"] == "12"


def test_osago_registration_or_inspection_forces_twenty_days():
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={
            "registration_country": "russia",
            "registration_or_inspection": True,
            "usage_period": "3",
        },
    )
    assert request.product_data_json["registration_or_inspection"] is True
    assert request.product_data_json["usage_period"] == "20_days"


def test_osago_registration_or_inspection_is_rejected_for_other_country():
    with pytest.raises(ValidationError):
        InsuranceRequestCreate(
            insurance_type="osago",
            product_data_json={
                "registration_country": "other",
                "registration_or_inspection": True,
            },
        )


@pytest.mark.parametrize("purpose", [
    "personal",
    "taxi",
    "training",
    "rental",
    "passenger_transport",
    "dangerous_goods",
    "road_special",
    "emergency_utility",
    "other",
])
def test_osago_accepts_all_usage_purposes(purpose):
    request = InsuranceRequestCreate(
        insurance_type="osago",
        product_data_json={"usage_purpose": purpose},
    )
    assert request.product_data_json["usage_purpose"] == purpose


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


@pytest.mark.parametrize("source", ["telegram", "max", "whatsapp", "phone", "email", "manual", "renewal", "other", "deal"])
def test_request_accepts_supported_sources(source):
    request = InsuranceRequestCreate(insurance_type="osago", source=source)
    assert request.source == source


def test_request_update_validates_status():
    request = InsuranceRequestUpdate(insurance_type="osago", status="awaiting_payment")
    assert request.status == "awaiting_payment"


def test_request_update_rejects_unknown_status():
    with pytest.raises(ValidationError):
        InsuranceRequestUpdate(insurance_type="osago", status="bogus")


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
        "is_foreign": False,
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


def test_driver_license_does_not_require_issue_date():
    data = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "7700",
            "license_number": "123456",
            "category_experience_start_dates": {"B": "2012-04-01"},
        },
    )
    assert data.role_data_json["license_number"] == "123456"
    assert "license_issue_date" not in data.role_data_json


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

def test_driver_license_accepts_foreign_series_and_number_without_masks():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "is_foreign": True,
            "license_country": "Польша",
            "license_series": "AB-1",
            "license_number": "XY 123-4567",
            "license_issue_date": "2021-02-03",
            "category_experience_start_dates": {"B": "2016-08-10"},
        },
    )
    assert participant.role_data_json["license_series"] == "AB-1"
    assert participant.role_data_json["license_number"] == "XY 123-4567"


def test_driver_previous_russian_license_has_only_document_and_name_data():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "7700",
            "license_number": "123456",
            "license_issue_date": "2020-01-15",
            "category_experience_start_dates": {"B": "2015-06-01"},
            "previous_license": {
                "series": "6600",
                "number": "654321",
                "previous_last_name": "Иванов",
                "previous_first_name": "Иван",
                "previous_middle_name": "Иванович",
            },
        },
    )
    previous = participant.role_data_json["previous_license"]
    assert set(previous) == {
        "is_foreign",
        "series",
        "number",
        "previous_name_unchanged",
        "previous_last_name",
        "previous_first_name",
        "previous_middle_name",
    }


def test_driver_license_accepts_formatted_russian_document():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "77 00",
            "license_number": "123 456",
            "license_issue_date": "2018-05-12",
            "category_experience_start_dates": {"B": "2012-04-01"},
        },
    )
    assert participant.role_data_json["license_series"] == "7700"
    assert participant.role_data_json["license_number"] == "123456"


def test_driver_license_accepts_foreign_document():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "is_foreign": True,
            "license_country": "Германия",
            "license_number": "A123456789",
            "license_issue_date": "2020-01-15",
            "category_experience_start_dates": {"B": "2015-06-01"},
        },
    )
    assert participant.role_data_json["is_foreign"] is True
    assert participant.role_data_json["license_country"] == "Германия"
    assert "license_series" not in participant.role_data_json


def test_driver_license_rejects_foreign_without_country():
    with pytest.raises(ValidationError):
        RequestParticipantCreate(
            client_id=uuid4(),
            role="driver",
            role_data_json={
                "is_foreign": True,
                "license_number": "A123456789",
                "license_issue_date": "2020-01-15",
                "category_experience_start_dates": {"B": "2015-06-01"},
            },
        )


def test_driver_previous_license_supports_foreign_document():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "7700",
            "license_number": "123456",
            "license_issue_date": "2020-01-15",
            "category_experience_start_dates": {"B": "2015-06-01"},
            "previous_license": {
                "is_foreign": True,
                "country": "Германия",
                "series": "DE",
                "number": "B987654321",
                "previous_name_unchanged": True,
                "previous_last_name": "Иванов",
                "previous_first_name": "Иван",
            },
        },
    )
    previous = participant.role_data_json["previous_license"]
    assert previous["is_foreign"] is True
    assert previous["country"] == "Германия"
    assert previous["series"] == "DE"
    assert previous["number"] == "B987654321"
    assert previous["previous_name_unchanged"] is True


def test_driver_previous_license_does_not_require_date_or_experience():
    participant = RequestParticipantCreate(
        client_id=uuid4(),
        role="driver",
        role_data_json={
            "license_series": "7700",
            "license_number": "123456",
            "license_issue_date": "2020-01-15",
            "category_experience_start_dates": {"B": "2015-06-01"},
            "previous_license": {
                "series": "6600",
                "number": "654321",
                "previous_name_unchanged": True,
            },
        },
    )
    previous = participant.role_data_json["previous_license"]
    assert "issue_date" not in previous
    assert "category_experience_start_dates" not in previous
