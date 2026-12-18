"""Backup archive: the database JSON plus the document scans in one ZIP file.

Pure parts run on a fake session. The lossless round-trip tests need a real PostgreSQL: they are skipped
unless TEST_DATABASE_URL is set, and then use a disposable schema (check_<n>), never the owner's data.
"""
import io
import json
import shutil
import zipfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from auto_insurer.db import Base
from auto_insurer.models import Client, ClientDocument, ClientDocumentFile
from auto_insurer.services import backup_archive
from auto_insurer.services.backup import BackupError, build_backup
from auto_insurer.services.backup import backup_file_name as json_file_name
from auto_insurer.services.backup_archive import (
    MANIFEST,
    SCANS_DIR,
    archive_preview,
    backup_file_name,
    build_archive,
    read_archive,
    restore_archive,
)
from auto_insurer.services.document_files import save_file

SCAN_BYTES = b"scan-bytes-\xf0\x9f\x93\x84"


def test_file_names_mark_the_scanless_variant():
    today = date(2026, 11, 30)
    assert backup_file_name(today) == "backup-2026-11-30.zip"
    assert backup_file_name(today, with_scans=False) == "backup-2026-11-30-noscans.zip"
    assert json_file_name(today) == "backup-2026-11-30.json"


class FakeSession:
    """A session whose only rows are the given document-file records."""

    def __init__(self, records):
        self.records = records

    def scalars(self, statement):
        model = statement.column_descriptions[0]["entity"]
        return SimpleNamespace(all=lambda: self.records if model is ClientDocumentFile else [])

    def scalar(self, statement):
        return self.records[0] if self.records else None


def _scan_record(stored_name="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.pdf"):
    names = [column.key for column in ClientDocumentFile.__mapper__.columns]
    values = {
        "document_id": UUID(int=7), "stored_name": stored_name, "file_name": "скан.pdf",
        "content_type": "application/pdf", "size_bytes": len(SCAN_BYTES),
    }
    return SimpleNamespace(**{name: values.get(name) for name in names})


def _with_scan_on_disk(tmp_path, stored_name="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa.pdf"):
    documents = tmp_path / "documents"
    documents.mkdir(parents=True, exist_ok=True)
    record = _scan_record(stored_name)
    (documents / record.stored_name).write_bytes(SCAN_BYTES)
    return FakeSession([record]), documents


def test_preview_warns_about_the_scanless_archive(tmp_path):
    session, documents = _with_scan_on_disk(tmp_path)
    included = archive_preview(session, build_archive(session, documents_dir=documents))
    excluded = archive_preview(session, build_archive(session, with_scans=False))
    assert included["ok"] and included.get("scans_count") == 1
    assert not any("нет сканов" in warning for warning in included["warnings"])
    assert excluded["ok"]
    assert any("нет сканов" in warning for warning in excluded["warnings"])


def test_archive_structure_manifest_and_backup_json(tmp_path):
    session, documents = _with_scan_on_disk(tmp_path)
    data = build_archive(session, documents_dir=documents)
    archive = zipfile.ZipFile(io.BytesIO(data))
    payload = json.loads(archive.read("backup.json").decode("utf-8"))
    manifest = json.loads(archive.read(MANIFEST).decode("utf-8"))
    assert payload["scans"] == "included"
    assert payload["format"] == "auto-insurer-backup"
    assert manifest["scans"] == "included" and manifest["scans_missing"] == []
    stored = [name for name in archive.namelist() if name.startswith(SCANS_DIR)]
    assert len(stored) == 1
    assert archive.read(stored[0]) == SCAN_BYTES


def test_scanless_archive_has_no_files_and_says_so(tmp_path):
    session, _documents = _with_scan_on_disk(tmp_path)
    archive = zipfile.ZipFile(io.BytesIO(build_archive(session, with_scans=False)))
    assert sorted(archive.namelist()) == ["backup.json", MANIFEST]
    assert json.loads(archive.read(MANIFEST))["scans"] == "excluded"
    assert json.loads(archive.read("backup.json"))["scans"] == "excluded"


def test_missing_scan_file_is_reported_not_fatal(tmp_path):
    session, documents = _with_scan_on_disk(tmp_path)
    for path in documents.iterdir():
        path.unlink()  # the file vanished from the disk
    data = build_archive(session, documents_dir=documents)
    manifest = json.loads(zipfile.ZipFile(io.BytesIO(data)).read(MANIFEST))
    assert manifest["scans_missing"] == [session.records[0].stored_name]


def test_read_archive_rejects_foreign_files():
    empty = io.BytesIO()
    with zipfile.ZipFile(empty, "w") as archive:
        archive.writestr("other.txt", "x")
    broken = io.BytesIO()
    with zipfile.ZipFile(broken, "w") as archive:
        archive.writestr("backup.json", "{not json")
    blobs = (b"not a zip", b"PK\x03\x04truncated", empty.getvalue(), broken.getvalue())
    for blob in blobs:
        with pytest.raises(BackupError):
            read_archive(blob)


def test_plain_json_backup_has_no_scans_flag():
    assert "scans" not in build_backup(FakeSession([]))


@pytest.fixture()
def database(tmp_path):
    """A disposable SQLite database with the real tables: (session factory, documents dir, safety dir)."""
    engine = create_engine(f"sqlite:///{tmp_path / 'archive.db'}")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine), tmp_path / "documents", tmp_path / "safety"
    finally:
        engine.dispose()


def _create_client_with_scan(session, documents):
    client = Client(
        id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван", is_nonresident=False
    )
    session.add(client)
    session.commit()
    document = ClientDocument(
        id=uuid4(), client_id=client.id, document_type="passport", title="Паспорт"
    )
    session.add(document)
    session.commit()
    save_file(session, document, data=SCAN_BYTES, file_name="скан.pdf", directory=documents)
    return client, document


def _wipe(session, documents):
    """A new machine: no rows and no scan files."""
    for table in reversed(Base.metadata.sorted_tables):
        session.execute(table.delete())
    session.commit()
    shutil.rmtree(documents)


def test_round_trip_restore_keeps_everything(database):
    factory, documents, safety = database
    session = factory()
    client, document = _create_client_with_scan(session, documents)
    stored_name = session.query(ClientDocumentFile).one().stored_name
    data = build_archive(session, documents_dir=documents)

    _wipe(session, documents)
    assert session.query(Client).count() == 0

    result = restore_archive(session, data, documents_dir=documents, safety_dir=safety)

    restored = session.get(Client, client.id)
    assert restored is not None and restored.last_name == "Иванов"
    assert session.get(ClientDocument, document.id) is not None
    record = session.query(ClientDocumentFile).one()
    assert record.document_id == document.id and record.file_name == "скан.pdf"
    assert record.stored_name == stored_name
    assert (documents / record.stored_name).read_bytes() == SCAN_BYTES
    assert result["scans_included"] is True and result["scans_restored"] == 1
    assert result["restored"]["clients"] == 1 and result["restored"]["client_document_files"] == 1
    assert Path(result["safety_copy"]).exists()
    session.close()  # release the connection so the fixture can drop the schema


def test_round_trip_restore_from_scanless_archive(database):
    factory, documents, safety = database
    session = factory()
    client, _document = _create_client_with_scan(session, documents)
    data = build_archive(session, with_scans=False)

    _wipe(session, documents)
    documents.mkdir()
    (documents / "leftover.pdf").write_bytes(b"not-touched")

    result = restore_archive(session, data, documents_dir=documents, safety_dir=safety)

    assert session.get(Client, client.id) is not None
    assert session.query(ClientDocumentFile).count() == 1  # the row comes from the JSON
    assert [path.name for path in documents.iterdir()] == ["leftover.pdf"]  # files on disk untouched
    assert result["scans_included"] is False and result["scans_restored"] == 0
    session.close()


def test_restore_keeps_files_inside_the_documents_directory(database):
    """A crafted archive must not write outside data/documents."""
    factory, documents, safety = database
    session = factory()
    _create_client_with_scan(session, documents)
    source = zipfile.ZipFile(io.BytesIO(build_archive(session, documents_dir=documents)))
    crafted = io.BytesIO()
    with zipfile.ZipFile(crafted, "w") as archive:
        for name in source.namelist():
            archive.writestr(name, source.read(name))
        archive.writestr(SCANS_DIR + "../../evil.pdf", b"x")

    _wipe(session, documents)
    with pytest.raises(BackupError):
        restore_archive(session, crafted.getvalue(), documents_dir=documents, safety_dir=safety)
    assert not (documents.parent / "evil.pdf").exists()
    assert session.query(ClientDocumentFile).count() == 0
    session.close()


def test_restore_reports_missing_scans_explicitly(database):
    factory, documents, safety = database
    session = factory()
    client, _document = _create_client_with_scan(session, documents)
    stored_name = session.query(ClientDocumentFile).one().stored_name
    source = zipfile.ZipFile(io.BytesIO(build_archive(session, documents_dir=documents)))
    crafted = io.BytesIO()
    with zipfile.ZipFile(crafted, "w") as archive:
        for name in source.namelist():
            if not name.startswith(SCANS_DIR):
                archive.writestr(name, source.read(name))

    _wipe(session, documents)
    result = restore_archive(session, crafted.getvalue(), documents_dir=documents, safety_dir=safety)

    assert result["partial"] is True
    assert result["scans_missing"] == [stored_name]
    assert session.get(Client, client.id) is not None
    assert not (documents / stored_name).exists()
    session.close()


def test_failed_database_restore_rolls_back_scan_files(database, monkeypatch):
    factory, documents, safety = database
    session = factory()
    client, _document = _create_client_with_scan(session, documents)
    stored_name = session.query(ClientDocumentFile).one().stored_name
    data = build_archive(session, documents_dir=documents)
    (documents / stored_name).write_bytes(b"old-content")

    def broken_restore(*args, **kwargs):
        raise BackupError("database restore failed")

    monkeypatch.setattr(backup_archive, "restore_backup", broken_restore)
    with pytest.raises(BackupError):
        restore_archive(session, data, documents_dir=documents, safety_dir=safety)

    assert (documents / stored_name).read_bytes() == b"old-content"
    assert session.get(Client, client.id) is not None
    session.close()


def test_restore_rejects_archive_with_backslash_paths(database):
    factory, documents, safety = database
    session = factory()
    data = build_archive(session, with_scans=False)
    source = zipfile.ZipFile(io.BytesIO(data))
    crafted = io.BytesIO()
    with zipfile.ZipFile(crafted, "w") as archive:
        for name in source.namelist():
            archive.writestr(name, source.read(name))
        archive.writestr(SCANS_DIR + "..\\evil.pdf", b"x")
    with pytest.raises(BackupError):
        restore_archive(session, crafted.getvalue(), documents_dir=documents, safety_dir=safety)
    session.close()
