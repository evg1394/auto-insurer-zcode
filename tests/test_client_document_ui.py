import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_client_card_exposes_reusable_document_registry():
    template = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/client-documents.js").read_text(encoding="utf-8")

    assert 'id="client-documents-section"' in template
    assert 'id="client-document-editor"' in template
    assert 'id="client-passport-summary"' in template
    assert 'id="edit-client-passport"' in template
    assert '<option value="passport">' not in template
    assert "path='/client-documents.js') }}?v=20261014-4" in template
    assert "'/api/clients/' + clientId + '/documents'" in script
    assert "method: editingDocumentId ? 'PUT' : 'POST'" in script


def test_client_document_ui_supports_vehicle_documents_and_history():
    template = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/client-documents.js").read_text(encoding="utf-8")

    assert 'value="vehicle_registration_certificate"' in template
    assert 'value="vehicle_passport"' in template
    assert 'value="electronic_vehicle_passport"' in template
    assert "document.is_current" in script
    assert not re.search(r"(?m)^\s*passport\s*:", script)
    assert "vehicle_id:" in script
