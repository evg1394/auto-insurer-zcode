"""НЭП adapter: mapping from a CRM snapshot to form values (runs the real JS in Node)."""
import copy
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.e2e.test_pampadu_fill import _snapshot

ROOT = Path(__file__).resolve().parents[1]


def _plan(snapshot):
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run([node, str(ROOT / "tests/js/elpolis_plan_check.js")], input=json.dumps(snapshot),
                          capture_output=True, text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_registered_as_fill_only_adapter():
    out = _plan({})
    assert out["adapters"] == ["elpolis"]
    source = (ROOT / "extension/adapters/elpolis.js").read_text(encoding="utf-8")
    assert "collectsResults: false" in source and "origin: ORIGIN" in source


def test_params_vehicle_and_people():
    plan = _plan(_snapshot())["plan"]
    assert plan["params"]["startDate"] == "01.12.2026" and plan["params"]["purpose"] == "Личная"
    assert plan["params"]["category"] == "B" and plan["params"]["legal"] is False
    assert plan["vehicle"]["stsNumber"] == "99 99 123456" and plan["vehicle"]["stsDate"] == "02.02.2019"
    assert plan["holder"]["fio"] == "Иванов Иван Петрович" and plan["holder"]["gender"] == "М"
    assert plan["ownerIsHolder"] is True and plan["holderIsDriver"] is True and plan["ownerIsDriver"] is False
    assert [d["fio"] for d in plan["drivers"]] == ["Иванова Иван Петрович"] and plan["drivers"][0]["gender"] == "Ж"


def test_unlimited_policy_has_no_drivers_and_unsupported_purpose_is_reported():
    snap = copy.deepcopy(_snapshot())
    snap["request"]["product_data_json"].update(driver_admission="unlimited", usage_purpose="rental")
    plan = _plan(snap)["plan"]
    assert plan["unlimited"] is True and plan["drivers"] == []
    assert plan["params"]["purpose"] == "" and plan["params"]["purposeWanted"] == "rental"


def test_empty_snapshot_does_not_crash():
    plan = _plan({})["plan"]
    assert plan["holder"] is None and plan["drivers"] == []
