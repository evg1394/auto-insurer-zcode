"""Behavioural checks for the clients page: table/cards toggle and search.

`tests/js/client_view_harness.js` runs the REAL theme.js and the REAL client-search handler
from app.js against a tiny fake DOM (Node only, no npm packages) and prints JSON. These tests
replace string-presence checks that let two real bugs through (an undefined `storage` helper
and search not hiding rows in the cards layout).
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
HARNESS = ROOT / "tests/js/client_view_harness.js"


@pytest.fixture(scope="module")
def harness() -> dict:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    completed = subprocess.run(
        [node, str(HARNESS)], capture_output=True, text=True, timeout=60, check=False
    )
    assert completed.returncode == 0, completed.stderr
    return json.loads(completed.stdout)


def test_theme_script_runs_without_errors(harness):
    assert harness["themeFresh"]["error"] is None
    assert harness["themeSavedCards"]["error"] is None


def test_view_toggle_switches_persists_and_restores(harness):
    fresh = harness["themeFresh"]
    assert fresh["initial"]["view"] == "table"
    assert fresh["afterCards"] == {
        "view": "cards", "tablePressed": "false", "cardsPressed": "true", "stored": "cards",
    }
    assert fresh["afterTable"]["view"] == "table"
    assert fresh["afterTable"]["tablePressed"] == "true"
    saved = harness["themeSavedCards"]
    assert saved["initial"]["view"] == "cards"
    assert saved["initial"]["cardsPressed"] == "true"


def test_theme_script_keeps_status_observer_working(harness):
    assert harness["themeFresh"]["observed"] is True


def test_narrow_screen_defaults_to_cards(harness):
    narrow = harness["themeNarrow"]
    assert narrow["error"] is None
    assert narrow["initial"]["view"] == "cards"
    assert narrow["initial"]["cardsPressed"] == "true"
    assert narrow["initial"]["stored"] == "cards"
    assert harness["themeFresh"]["initial"]["view"] == "table"  # desktop keeps the table


def test_client_search_filters_rows_and_shows_empty_message(harness):
    search = harness["search"]
    assert search["error"] is None
    assert search["match"]["hidden"] == [False, True, True]
    assert search["match"]["emptyHidden"] is True
    assert search["phone"]["hidden"] == [True, False, True]
    assert search["noMatch"]["hidden"] == [True, True, True]
    assert search["noMatch"]["emptyHidden"] is False
    assert search["cleared"]["hidden"] == [False, False, False]
    assert search["cleared"]["emptyHidden"] is True


def test_theme_script_has_no_undefined_storage_helper():
    script = (STATIC / "theme.js").read_text(encoding="utf-8")
    assert re.search(r"\bconst store\s*=", script)
    assert not re.search(r"\bstorage\.(get|set)\(", script)


def test_hidden_rows_stay_hidden_in_cards_layout():
    # `hidden` is overridden by `display: grid/block` unless CSS re-hides those rows.
    css = (STATIC / "app.css").read_text(encoding="utf-8")
    assert 'tr.client-row[hidden] { display: none; }' in css
    assert 'tbody tr[hidden] { display: none; }' in css


def test_clients_page_has_empty_search_result_row():
    template = (TEMPLATES / "clients.html").read_text(encoding="utf-8")
    assert 'id="client-search-empty"' in template


def test_clients_page_has_page_size_and_pager():
    template = (TEMPLATES / "clients.html").read_text(encoding="utf-8")
    for identifier in ("clients-per-page", "clients-page-info", "clients-prev", "clients-next"):
        assert f'id="{identifier}"' in template
    assert '<option value="all">все</option>' in template
    script = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function paginateClients" in script and "perPageSelect" in script
