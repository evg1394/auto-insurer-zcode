"""Request form: connector buttons are optional, escaped, and never replace manual entry."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src/auto_insurer/web"
SCRIPT = (WEB / "static/request-ui.js").read_text(encoding="utf-8")
MODAL = (WEB / "templates/request_modal.html").read_text(encoding="utf-8")


def test_connector_list_failure_falls_back_to_no_buttons():
    assert "fetch('/api/connectors')" in SCRIPT
    assert ".catch(() => [])" in SCRIPT
    assert "connectors.filter(item => item.available)" in SCRIPT


def test_connector_text_is_escaped_and_run_endpoint_used():
    assert "escapeHtml(item.title)" in SCRIPT and "escapeHtml(item.code)" in SCRIPT
    assert "/calculations/run" in SCRIPT


def test_manual_attempt_button_and_manual_quote_entry_remain():
    assert "data-create-calculation" in SCRIPT
    assert 'id="request-add-quote"' in MODAL


def test_failed_attempt_reason_is_shown_to_user():
    assert "attempt.error_message" in SCRIPT and "Предложения можно внести вручную" in SCRIPT
