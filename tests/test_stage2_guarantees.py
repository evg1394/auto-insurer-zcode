"""Guards for lifecycle guarantees from the product spec (history is never rewritten, cleanup never
deletes client/vehicle/request/policy data, a failed document load never wipes the saved selection).
They read the source on purpose: the invariants are structural and need no database."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/auto_insurer"


def _read(relative: str) -> str:
    return (SRC / relative).read_text(encoding="utf-8")


def test_snapshots_are_append_only():
    api = _read("api.py")
    snapshot_routes = re.findall(r'@app\.(\w+)\(\s*"/api/requests/\{request_id\}/snapshots"', api)
    assert sorted(snapshot_routes) == ["get", "post"]
    for path in (SRC / "services").glob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "update(RequestDataSnapshot" not in text, path.name
        assert "delete(RequestDataSnapshot" not in text, path.name
        assert "session.delete(snapshot" not in text, path.name


def test_calculation_attempt_freezes_a_copy_of_the_snapshot():
    text = _read("services/calculations.py")
    assert "request_snapshot_json=dict(latest_snapshot.data_json)" in text


def test_stale_cleanup_deletes_only_calculation_attempts():
    text = _read("services/stale_calculations.py")
    deletions = re.findall(r"session\.delete\((\w+)\)", text)
    assert deletions == ["attempt"]
    for protected in ("Client", "Vehicle", "InsuranceRequest", "IssuedPolicy", "RequestDataSnapshot"):
        assert f"delete({protected}" not in text


def test_request_save_is_blocked_while_documents_are_loading_or_failed_to_load():
    script = (SRC / "web/static/request-ui.js").read_text(encoding="utf-8")
    guard = script.index("if (requestDocumentsLoading || requestDocumentsLoadFailed)")
    selection_put = script.index("'/documents', {\n        method: 'PUT'")
    assert guard < selection_put
    assert "Выбор документов не изменён" in script


def test_document_selection_only_accepts_applicable_documents():
    text = _read("services/request_documents.py")
    assert "unique_ids.issubset(applicable_ids)" in text
    assert "Один документ нельзя выбрать несколько раз." in text
