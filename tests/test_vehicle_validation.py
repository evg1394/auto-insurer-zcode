from datetime import date

import pytest
from pydantic import ValidationError

from auto_insurer.schemas import VehicleCreate


def test_vehicle_normalizes_registration_and_vin():
    vehicle = VehicleCreate(
        make=" Toyota ",
        registration_number="а123вс777",
        vin=" jtdbf3fk103123456 ".upper(),
    )
    assert vehicle.make == "Toyota"
    assert vehicle.registration_number == "А123ВС777"
    assert vehicle.vin == "JTDBF3FK103123456"


@pytest.mark.parametrize(
    "vin",
    [
        "JTDBF3FK10312345I",
        "JTDBF3FK10312345O",
        "JTDBF3FK10312345Q",
        "JTDBF3FK10312345",
    ],
)
def test_vehicle_rejects_invalid_vin(vin):
    with pytest.raises(ValidationError):
        VehicleCreate(vin=vin)


def test_vehicle_requires_basic_identity():
    with pytest.raises(ValidationError):
        VehicleCreate(year=2020)


def test_vehicle_can_use_body_or_chassis_number_without_vin():
    body_vehicle = VehicleCreate(body_number="КУЗОВ123")
    chassis_vehicle = VehicleCreate(chassis_number="ШАССИ456")
    assert body_vehicle.body_number == "КУЗОВ123"
    assert chassis_vehicle.chassis_number == "ШАССИ456"


def test_pts_requires_issue_date_and_valid_mask():
    vehicle = VehicleCreate(
        make="Lada",
        model="Granta",
        pts_type="ПТС",
        pts_series="11аа",
        pts_number="123456",
        pts_issue_date=date(2025, 5, 12),
    )
    assert vehicle.pts_type == "pts"
    assert vehicle.pts_series == "11АА"


def test_pts_rejects_bad_series_or_number():
    with pytest.raises(ValidationError):
        VehicleCreate(pts_type="pts", pts_series="11А1", pts_number="123456", pts_issue_date=date(2025, 1, 1))
    with pytest.raises(ValidationError):
        VehicleCreate(pts_type="pts", pts_series="11АА", pts_number="12345", pts_issue_date=date(2025, 1, 1))


def test_pts_requires_issue_date():
    with pytest.raises(ValidationError):
        VehicleCreate(pts_type="pts", pts_series="11АА", pts_number="123456")


def test_epts_requires_15_digits_and_issue_date():
    vehicle = VehicleCreate(
        make="Lada",
        model="Granta",
        pts_type="EPTS",
        pts_number="123456789012345",
        pts_issue_date=date(2025, 5, 12),
    )
    assert vehicle.pts_type == "epts"
    assert vehicle.pts_series is None


def test_epts_rejects_series_and_wrong_number():
    with pytest.raises(ValidationError):
        VehicleCreate(pts_type="epts", pts_series="11АА", pts_number="123456789012345", pts_issue_date=date(2025, 1, 1))
    with pytest.raises(ValidationError):
        VehicleCreate(pts_type="epts", pts_number="12345678901234", pts_issue_date=date(2025, 1, 1))


@pytest.mark.parametrize("series", ["1234", "12АА"])
def test_sts_accepts_standard_and_rare_series(series):
    vehicle = VehicleCreate(
        make="Lada",
        model="Granta",
        sts_series=series,
        sts_number="123456",
        sts_issue_date=date(2025, 5, 12),
    )
    assert vehicle.sts_series == series


def test_sts_requires_date_and_full_document():
    with pytest.raises(ValidationError):
        VehicleCreate(sts_series="1234", sts_number="123456")
    with pytest.raises(ValidationError):
        VehicleCreate(sts_series="1234", sts_issue_date=date(2025, 1, 1))


def test_special_document_mode_allows_psm_and_foreign_formats():
    vehicle = VehicleCreate(
        make="Квадроцикл",
        special_document_mode=True,
        special_document_type="PSM",
        pts_series="SERIES-ABC",
        pts_number="FOREIGN-123/XYZ",
        pts_issue_date=date(2025, 5, 12),
        sts_series="ANY-SERIES",
        sts_number="ANY-NUMBER",
        sts_issue_date=date(2025, 5, 12),
    )
    assert vehicle.special_document_mode is True
    assert vehicle.special_document_type == "psm"
    assert vehicle.pts_type is None


def test_special_document_mode_requires_type_when_document_data_exists():
    with pytest.raises(ValidationError):
        VehicleCreate(
            make="Квадроцикл",
            special_document_mode=True,
            pts_number="FOREIGN-123/XYZ",
            pts_issue_date=date(2025, 5, 12),
        )


def test_vehicle_can_have_no_registration_data_and_can_use_epts():
    vehicle = VehicleCreate(make="Lada", model="Granta")
    assert vehicle.registration_number is None
    assert vehicle.sts_number is None
    assert vehicle.pts_type is None
