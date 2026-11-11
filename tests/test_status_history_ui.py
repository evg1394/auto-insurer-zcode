import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/auto_insurer/web/static/request-ui.js"


def test_status_history_rows_render_correctly():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    completed = subprocess.run(
        [node, str(ROOT / "tests/js/render_status_history_check.js"), str(SCRIPT)],
        capture_output=True, text=True, timeout=60, check=False,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert "request-empty" in result["empty"]
    assert result["itemCount"] == 2
    assert result["transition"] and result["sourceLabel"] and result["nullFromShown"]
    assert result["unknownSourceKept"]


def test_history_is_loaded_when_a_request_opens_and_after_calculation_changes():
    script = SCRIPT.read_text(encoding="utf-8")
    assert "/status-history" in script
    assert script.count("loadRequestStatusHistory(") >= 3  # definition + open + refresh
    assert script.count("getElementById('request-status-history')?.remove()") == 2


def test_no_literal_question_mark_separators_in_script_strings():
    import re

    script = SCRIPT.read_text(encoding="utf-8")
    # A "?" used as a separator between concatenated strings (a ternary is `cond ? 'a' : 'b'`).
    assert not re.search(r"\+\s*' \? '\s*\+", script)
    assert "' ? ? '" not in script
    assert "' ? ('" not in script
