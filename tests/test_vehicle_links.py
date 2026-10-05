from auto_insurer.models import ClientVehicleLink, Vehicle
from auto_insurer.schemas import VehicleRead, VehicleSearchResult


def test_client_vehicle_link_is_distinct_from_vehicle_legal_roles():
    assert ClientVehicleLink.__tablename__ == "client_vehicle_links"
    assert {"client_id", "vehicle_id"} <= set(ClientVehicleLink.__table__.columns.keys())
    assert "client_id" not in Vehicle.__table__.columns


def test_vehicle_read_carries_direct_or_related_association_metadata():
    vehicle_id = "00000000-0000-0000-0000-000000000001"
    assert VehicleRead.model_fields["association_type"].default == "direct"
    assert VehicleRead.model_fields["association_client_id"].default is None
    assert VehicleRead.model_fields["association_client_name"].default is None
    assert "associated_client_names" in VehicleSearchResult.model_fields
