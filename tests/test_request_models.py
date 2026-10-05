from auto_insurer.models import InsuranceRequest, InsuredObject, RequestObject, RequestParticipant


def test_request_foundation_models_have_expected_tables_and_relationship_keys():
    assert InsuranceRequest.__tablename__ == "requests"
    assert RequestParticipant.__tablename__ == "request_participants"
    assert InsuredObject.__tablename__ == "insured_objects"
    assert RequestObject.__tablename__ == "request_objects"

    assert {"id", "client_id", "insurance_type", "status", "source", "title", "product_data_json"} <= set(
        InsuranceRequest.__table__.columns.keys()
    )
    assert {"request_id", "client_id", "role", "role_data_json"} <= set(
        RequestParticipant.__table__.columns.keys()
    )
    assert {"id", "object_type", "vehicle_id", "data_json"} <= set(
        InsuredObject.__table__.columns.keys()
    )
    assert {"request_id", "insured_object_id", "role"} <= set(
        RequestObject.__table__.columns.keys()
    )


def test_request_object_links_vehicle_without_making_vehicle_a_request_participant():
    assert "vehicle_id" in InsuredObject.__table__.columns
    assert "vehicle_id" not in RequestParticipant.__table__.columns
