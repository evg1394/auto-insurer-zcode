from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_request_list_has_no_mojibake_or_question_mark_labels():
    source = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert r"\u0420\u0430\u0441\u0447\u0451\u0442: " in source
    assert r"\u041f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u0439: " in source
    assert "?-???" not in source
    assert "????" not in source


def test_driver_license_editor_uses_neutral_current_label():
    source = (ROOT / "src/auto_insurer/web/static/app.js").read_text(encoding="utf-8")
    current_label = "".join(map(chr, [0x0422, 0x0435, 0x043A, 0x0443, 0x0449, 0x0435, 0x0435]))
    assert current_label in source
    assert "".join(map(chr, [0x0418, 0x0437, 0x043C, 0x0435, 0x043D, 0x0438, 0x0442, 0x044C])) in source


def test_quote_action_labels_currency_and_loading_state_are_valid():
    source = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert r"\u20bd" in source
    assert r"\u2026" in source
    assert 'data-quote-action="offered"' in source
    assert "request-history" in source
