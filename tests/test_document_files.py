"""Scanned copies of client documents: storage rules and the upload/download API."""
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.db import get_session
from auto_insurer.services import document_files
from auto_insurer.services.document_files import (
    DocumentFileError,
    download_headers,
    save_file,
)

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class FakeSession:
    def __init__(self, document=None, existing=None):
        self.document = document
        self.existing = existing
        self.added = []
        self.deleted = []
        self.committed = 0
        self.refreshed = []

    def get(self, model, key):
        return self.document

    def scalar(self, statement):
        return self.existing

    def add(self, record):
        self.added.append(record)

    def delete(self, record):
        self.deleted.append(record)

    def commit(self):
        self.committed += 1

    def refresh(self, record):
        self.refreshed.append(record)


def _document(client_id=None):
    return SimpleNamespace(id=uuid4(), client_id=client_id or uuid4())


def test_save_file_writes_bytes_under_a_random_name(tmp_path):
    document = _document()
    session = FakeSession(document=document)
    record = save_file(
        session, document,
        data=b"%PDF-1.4 test",
        file_name="СТС 99 99 123456.pdf",
        content_type="application/pdf",
        directory=tmp_path,
    )
    stored = tmp_path / record.stored_name
    assert stored.read_bytes() == b"%PDF-1.4 test"
    assert record.file_name == "СТС 99 99 123456.pdf"
    assert record.content_type == "application/pdf"
    assert record.size_bytes == 13
    assert record.stored_name.endswith(".pdf")
    assert session.committed == 1


def test_only_allowed_types_and_size():
    document = _document()
    session = FakeSession(document=document)
    with pytest.raises(DocumentFileError):
        save_file(session, document, data=b"x", file_name="virus.exe", directory=Path("."))
    with pytest.raises(DocumentFileError):
        save_file(session, document, data=b"", file_name="scan.pdf", directory=Path("."))
    with pytest.raises(DocumentFileError):
        save_file(
            session, document,
            data=b"x" * (document_files.MAX_BYTES + 1),
            file_name="big.pdf", directory=Path("."),
        )


def test_replacing_a_scan_removes_the_old_file(tmp_path):
    document = _document()
    old_name = "old.pdf"
    (tmp_path / old_name).write_bytes(b"old")
    existing = SimpleNamespace(
        file_name="old.pdf", stored_name=old_name, content_type="application/pdf",
        size_bytes=3, document_id=document.id,
    )
    session = FakeSession(document=document, existing=existing)
    record = save_file(
        session, document, data=b"new", file_name="new.pdf", directory=tmp_path
    )
    assert record is existing
    assert not (tmp_path / old_name).exists()
    assert (tmp_path / existing.stored_name).read_bytes() == b"new"


def test_download_header_keeps_the_original_name():
    record = SimpleNamespace(file_name="СТС 99 99 123456.pdf")
    headers = download_headers(record)
    assert "filename*=UTF-8''" in headers["Content-Disposition"]
    assert headers["X-Content-Type-Options"] == "nosniff"


def test_api_upload_download_delete(monkeypatch, tmp_path):
    client_id, document_id = uuid4(), uuid4()
    document = SimpleNamespace(id=document_id, client_id=client_id)
    calls = {}

    def fake_save(session, doc, *, data, file_name, content_type=None):
        calls["bytes"] = data
        calls["name"] = file_name
        return SimpleNamespace(
            id=uuid4(), file_name=file_name, content_type="application/pdf",
            size_bytes=len(data), created_at=datetime(2026, 11, 17, tzinfo=UTC),
        )

    monkeypatch.setattr(api.document_files, "open_document", lambda *a: document)
    monkeypatch.setattr(api.document_files, "save_file", fake_save)
    api.app.dependency_overrides[get_session] = lambda: object()
    try:
        response = TestClient(api.app).post(
            f"/api/clients/{client_id}/documents/{document_id}/file",
            content=b"%PDF-1.4",
            headers={"X-File-Name": "%D0%A1%D0%A2%D0%A1.pdf", "Content-Type": "application/pdf"},
        )
        assert response.status_code == 201
        assert calls["name"] == "СТС.pdf"
        assert calls["bytes"] == b"%PDF-1.4"
    finally:
        api.app.dependency_overrides.clear()


def test_api_rejects_missing_document(monkeypatch):
    monkeypatch.setattr(api.document_files, "open_document", lambda *a: None)
    api.app.dependency_overrides[get_session] = lambda: object()
    try:
        response = TestClient(api.app).post(
            f"/api/clients/{uuid4()}/documents/{uuid4()}/file", content=b"x"
        )
        assert response.status_code == 404
    finally:
        api.app.dependency_overrides.clear()


def test_ui_has_scan_controls():
    script = (STATIC / "client-documents.js").read_text(encoding="utf-8")
    assert "data-attach-file" in script and "data-remove-file" in script
    assert "/file'" in script and "X-File-Name" in script
    assert "20 * 1024 * 1024" in script
    page = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
    assert "client-documents.js" in page
    assert all(extension in script for extension in (".pdf", ".jpg", ".png", ".webp"))
