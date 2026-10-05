from auto_insurer.models import ClientVehicleLink, Vehicle
from auto_insurer.schemas import VehicleRead, VehicleSearchResult


def test_client_vehicle_link_is_distinct_from_vehicle_legal_roles():
    assert ClientVehicleLink.__tablename__ == "client_vehicle_links"
    assert {"client_id", "vehicle_id"} <= set(ClientVehicleLink.__table__.columns.keys())
    assert "client_id" not in Vehicle.__table__.columns


def test_vehicle_has_category_for_product_specific_request_logic():
    assert "vehicle_category" in Vehicle.__table__.columns
    assert Vehicle.__table__.columns["vehicle_category"].type.length == 1


def test_vehicle_read_carries_direct_or_related_association_metadata():
    assert VehicleRead.model_fields["association_type"].default == "direct"
    assert VehicleRead.model_fields["association_client_id"].default is None
    assert VehicleRead.model_fields["association_client_name"].default is None
    assert "associated_client_names" in VehicleSearchResult.model_fields


def test_vehicle_supports_foreign_registration_state_separately_from_special_documents():
    assert "is_foreign_registered" in Vehicle.__table__.columns
    assert VehicleRead.model_fields["is_foreign_registered"].default is False


def test_client_vehicle_list_can_be_restricted_to_direct_owner_links():
    import inspect

    from auto_insurer.services.vehicles import list_client_vehicles

    parameter = inspect.signature(list_client_vehicles).parameters["include_related"]
    assert parameter.default is True
