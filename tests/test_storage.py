"""Storage overview and safe garbage cleanup for the data page."""
from pathlib import Path
from types import SimpleNamespace

from auto_insurer.services import storage

ROOT = Path(__file__).resolve().parents[1]


class _FakeSession:
    def __init__(self):
        self.committed = 0
        self.executed = []

    def scalar(self, statement):
        sql = str(statement)
        if "page_count" in sql:
            return 1000
        if "page_size" in sql:
            return 5000
        if "archived_at" in sql:
            return 1
        if "deleted_items" in sql:
            return 4
        if "idempotency_keys" in sql:
            return 7
        return 0

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: ["kept.bin"])

    def execute(self, statement):
        self.executed.append(statement)
        return SimpleNamespace(rowcount=2)

    def commit(self):
        self.committed += 1


def _dirs(tmp_path):
    documents = tmp_path / "documents"
    documents.mkdir()
    (documents / "kept.bin").write_bytes(b"0123456789")
    (documents / "orphan.bin").write_bytes(b"01234567890123456789")
    backups = tmp_path / "backups"
    backups.mkdir()
    (backups / "before-danger.json").write_bytes(b"12345")
    imports = tmp_path / "imports"
    imports.mkdir()
    (imports / "token.bin").write_bytes(b"abc")
    return documents, backups, imports


def test_storage_overview_reports_database_folders_and_orphans(tmp_path):
    documents, backups, imports = _dirs(tmp_path)
    data = storage.storage_overview(
        _FakeSession(), documents_dir=documents, backups_dir=backups, imports_dir=imports,
    )
    assert data["database_bytes"] == 5_000_000
    assert data["documents"] == {"files": 2, "bytes": 30}
    assert data["backups"] == {"files": 1, "bytes": 5}
    assert data["imports"] == {"files": 1, "bytes": 3}
    assert data["orphaned_documents"] == {"files": 1, "bytes": 20}
    assert data["trash_clients"] == 1
    assert data["trash_items"] == 4 and data["idempotency_keys"] == 7


def test_missing_folders_report_zero():
    assert storage._dir_stats(Path("no-such-folder")) == {"files": 0, "bytes": 0}


def test_cleanup_runs_safe_steps_and_keeps_a_safety_copy(monkeypatch, tmp_path):
    safety = tmp_path / "before-danger.json"
    calls = {}
    monkeypatch.setattr(storage, "write_safety_copy", lambda session: safety)
    monkeypatch.setattr(
        storage, "cleanup_stale_calculations",
        lambda session, today=None: {"deleted_attempts": 3, "marked_for_recalculation": 1},
    )
    monkeypatch.setattr(storage, "cleanup_idempotency", lambda session: 5)
    monkeypatch.setattr(storage, "cleanup_imports", lambda hours: calls.setdefault("hours", hours))
    session = _FakeSession()
    result = storage.cleanup_garbage(session)
    assert result == {
        "stale_attempts": 3, "stale_marked": 1, "idempotency_keys": 5,
        "trash_items": 2, "safety_copy": str(safety),
    }
    assert calls["hours"] == storage.IMPORT_RETENTION_HOURS
    assert session.committed == 1


def test_storage_routes_exist():
    api = (ROOT / "src/auto_insurer/api.py").read_text(encoding="utf-8")
    assert '"/api/maintenance/storage"' in api
    assert '"/api/maintenance/cleanup"' in api
