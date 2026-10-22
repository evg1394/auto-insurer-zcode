from pathlib import Path

from auto_insurer.models import RequestDataSnapshot

ROOT = Path(__file__).resolve().parents[1]


def test_request_data_snapshot_model_is_versioned_and_request_scoped():
    table = RequestDataSnapshot.__table__
    assert table.name == "request_data_snapshots"
    assert {"id", "request_id", "version", "snapshot_type", "data_json", "created_at"} <= set(
        table.columns.keys()
    )
    assert any(
        constraint.name == "uq_request_data_snapshots_request_version"
        for constraint in table.constraints
    )


def test_request_snapshot_api_is_readable_and_creates_new_versions():
    api = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    service = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    assert '"/api/requests/{request_id}/snapshots"' in api
    assert "def create_request_snapshot(" in service
    assert "version=(latest or 0) + 1" in service
    assert '"primary_client": client_payload(request.client)' in service
    assert '"driver_licenses"' in service
    assert '"addresses"' in service
    assert '"documents"' in service


def test_request_form_creates_snapshot_after_saving_participants_and_vehicle():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    template = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
    vehicle_save = script.index("Не удалось привязать транспорт к заявке.")
    snapshot_save = script.index("/api/requests/' + requestId + '/snapshots")
    modal_close = script.index("modal.hidden = true;", snapshot_save)
    assert vehicle_save < snapshot_save < modal_close
    assert "path='/request-ui.js') }}?v=20261019-1" in template
