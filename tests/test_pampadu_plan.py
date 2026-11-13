"""Pampadu adapter: the mapping from a CRM snapshot to form values (runs the real JS in Node)."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def out():
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    done = subprocess.run([node, str(ROOT / "tests/js/pampadu_plan_check.js")], capture_output=True,
                          text=True, timeout=60, check=False)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def test_adapter_is_registered_as_fill_only_aggregator(out):
    assert out["adapter"] == ["pampadu"]
    source = (ROOT / "extension/adapters/pampadu.js").read_text(encoding="utf-8")
    assert "collectsResults: false" in source and "providerType: 'aggregator'" in source


def test_params_vehicle_and_dates(out):
    plan = out["plan"]
    assert plan["params"] == {"ownerStatus": "Физическое лицо", "category": "B", "purpose": "Личная",
                              "startDate": "01.12.2026", "trailer": False}
    assert plan["vehicle"]["make"] == "Toyota" and plan["vehicle"]["year"] == "2018"
    assert plan["vehicle"]["stsNumber"] == "99 99 123456" and plan["vehicle"]["stsDate"] == "02.02.2019"


def test_holder_owner_and_driver_roles(out):
    plan = out["plan"]
    assert plan["holder"]["passport"] == "4512 345678" and plan["holder"]["birthDate"] == "17.05.1990"
    assert plan["ownerIsHolder"] is True and plan["holderIsDriver"] is True
    assert [d["lastName"] for d in plan["drivers"]] == ["Иванова"]
    assert plan["drivers"][0]["gender"] == "ЖЕН" and plan["drivers"][0]["experienceStart"] == "04.03.2012"
    assert plan["contacts"] == {"phone": "+7 (912) 345-67-89", "email": "a@b.ru"}


def test_unlimited_policy_has_no_drivers(out):
    assert out["unlimited"]["unlimited"] is True and out["unlimited"]["drivers"] == []
    assert out["unlimited"]["holderIsDriver"] is False


def test_empty_snapshot_does_not_crash(out):
    assert out["empty"]["holder"] is None and out["empty"]["drivers"] == []
