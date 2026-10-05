from pydantic import ValidationError
import pytest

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
