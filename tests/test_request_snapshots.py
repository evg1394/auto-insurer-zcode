from pathlib import Path

from sqlalchemy.exc import IntegrityError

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
    assert "(latest or 0) + 1" in service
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
    assert "path='/request-ui.js') }}?v=20261207-8" in template


def test_request_document_selection_model_and_migration_are_request_scoped():
    from auto_insurer.models import RequestDocumentSelection

    table = RequestDocumentSelection.__table__
    assert table.name == "request_document_selections"
    assert {"id", "request_id", "client_document_id", "selected_at"} <= set(table.columns.keys())
    assert any(
        constraint.name == "uq_request_document_selections_request_document"
        for constraint in table.constraints
    )
    migration = (ROOT / "alembic/versions/0024_request_document_selections.py").read_text(encoding="utf-8")
    assert 'down_revision = "0023_request_data_snapshots"' in migration
    assert 'ForeignKey("client_documents.id", ondelete="RESTRICT")' in migration


def test_request_document_selection_api_and_snapshot_use_selected_documents():
    api = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    service = (ROOT / "src/auto_insurer/services/request_documents.py").read_text(encoding="utf-8")
    snapshots = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    assert '"/api/requests/{request_id}/documents"' in api
    assert "def replace_request_document_selections(" in service
    assert "selected_documents" in snapshots
    assert "RequestDocumentSelection" in snapshots
    assert "document_ids = selected_ids_by_client.get(client.id, set())" in snapshots


def test_request_form_saves_document_selection_before_creating_snapshot():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    template = (ROOT / "src/auto_insurer/web/templates/request_modal.html").read_text(encoding="utf-8")
    selection_save = script.index("selected_document_ids: selectedDocumentIds")
    snapshot_save = script.index("/api/requests/' + requestId + '/snapshots")
    assert selection_save < snapshot_save
    assert 'id="request-documents-list"' in template


def test_request_document_load_failure_does_not_silently_clear_selection():
    script = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "let requestDocumentsLoadFailed = false;" in script
    assert "if (requestDocumentsLoading || requestDocumentsLoadFailed)" in script
    assert "Повторить загрузку" in script
    assert "чтобы случайно не потерять сохранённый выбор" in script


class _SnapshotSession:
    """Minimal session stand-in for the snapshot version retry."""

    def __init__(self, latest_versions, fail_commits):
        self._versions = list(latest_versions)
        self._fail_commits = fail_commits
        self.commits = 0
        self.rollbacks = 0
        self.rows = []

    def scalar(self, statement):
        return self._versions.pop(0)

    def add(self, row):
        self.rows.append(row)

    def commit(self):
        self.commits += 1
        if self.commits <= self._fail_commits:
            raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    def rollback(self):
        self.rollbacks += 1

    def refresh(self, row):
        pass


def test_snapshot_version_conflict_is_retried_with_the_next_version():
    from auto_insurer.services.requests import _insert_request_snapshot

    session = _SnapshotSession([4, 5], fail_commits=1)
    row = _insert_request_snapshot(session, "request", {"app": 1})
    assert row.version == 6
    assert session.commits == 2
    assert session.rollbacks == 1


def test_snapshot_version_conflict_stops_after_the_last_retry():
    from auto_insurer.services.requests import _insert_request_snapshot

    session = _SnapshotSession([4, 6, 8], fail_commits=3)
    try:
        _insert_request_snapshot(session, "request", {"app": 1})
    except IntegrityError:
        pass
    else:
        raise AssertionError("a persistent conflict must surface as an IntegrityError")
    assert session.commits == 3
