import json
import os
import re
import shutil
import subprocess
from datetime import date
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"
TEMPLATES = ROOT / "src/auto_insurer/web/templates"


@pytest.mark.parametrize(
    "timezone", ["Europe/Moscow", "Asia/Vladivostok", "America/Los_Angeles", "UTC"]
)
def test_dashboard_day_windows_are_correct_in_every_time_zone(timezone):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    completed = subprocess.run(
        [node, str(ROOT / "tests/js/dashboard_dates_harness.js"), str(TEMPLATES / "index.html")],
        capture_output=True, text=True, timeout=60, check=False,
        env={**os.environ, "TZ": timezone},
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert [str(result[key]) for key in ("overdue", "todayCount", "weekCount")] == ["1", "2", "8"]
    assert result["todayList"] == result["expectedToday"]
    assert result["nextList"] == result["expectedNext"]
    # A task already taken into work is not «requires attention», but it is still today's work.
    assert result["attention"] == ["t-1", "t0"]


def test_local_dates_are_never_taken_from_raw_utc_iso_strings():
    # `date.toISOString().slice(0, 10)` is the UTC day, so for a local-midnight Date it can name
    # the wrong day. Every date-only extraction must go through the timezone-offset correction.
    sources = [p.read_text(encoding="utf-8") for p in STATIC.glob("*.js")]
    sources += [p.read_text(encoding="utf-8") for p in TEMPLATES.glob("*.html")]
    for text in sources:
        for match in re.finditer(r"\.toISOString\(\)\.slice\(0,\s*10\)", text):
            before = text[max(0, match.start() - 60): match.start()]
            assert "getTimezoneOffset()*60000)" in before.replace(" ", ""), before


def _render_dashboard(tasks):
    env = Environment(loader=FileSystemLoader(TEMPLATES))
    env.globals["url_for"] = lambda _name, path="": "/static" + path
    return env.get_template("index.html").render(
        tasks=tasks, clients=[], request=NS(url=NS(path="/")), app_name="Auto Insurer CRM"
    )


def _task(**overrides):
    values = {
        "id": "t1", "client_id": "c1", "client_name": "Иванов Пётр", "request_id": None,
        "request_title": None, "title": "Позвонить", "start_date": date(2026, 11, 11),
        "due_date": date(2026, 11, 12), "recurrence": "none",
    }
    values.update(overrides)
    return NS(**values)


def test_dashboard_task_links_to_its_request():
    html = _render_dashboard([_task(request_id="r9", request_title="ОСАГО Toyota")])
    assert 'href="/requests/r9"' in html
    assert "Заявка: ОСАГО Toyota" in html


def test_dashboard_task_without_request_has_no_request_link():
    html = _render_dashboard([_task()])
    task_block = html.split('id="task-list"')[1].split("attention-empty")[0]
    assert "Позвонить" in task_block and "task-request-link" not in task_block


def test_pipeline_card_opens_the_exact_request():
    script = (STATIC / "pipeline.js").read_text(encoding="utf-8")
    assert "'/requests/'+encodeURIComponent(item.id)" in script


def test_request_deep_link_opens_client_then_request_and_cleans_the_url():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    block = script[script.index("const requestToOpen"):]
    assert "await openRequestEditor(requestToOpen)" in block
    assert "window.openClient" not in block  # a request never opens the client card behind it
    assert "searchParams.delete('request')" in block
    app = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "clientIdToOpen && !clientOpenParams.get('request')" in app
