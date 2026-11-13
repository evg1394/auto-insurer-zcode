"""The browser extension package: manifest sanity and the rules that keep it safe."""
import json
import re
from pathlib import Path

EXT = Path(__file__).resolve().parents[1] / "extension"
MANIFEST = json.loads((EXT / "manifest.json").read_text(encoding="utf-8"))


def test_manifest_v3_with_minimal_permissions():
    assert MANIFEST["manifest_version"] == 3
    # activeTab + scripting only serve the manual "describe this page" tool (runs on click, active tab only)
    assert set(MANIFEST["permissions"]) <= {"storage", "tabs", "activeTab", "scripting"}
    assert all(h.startswith(("http://127.0.0.1", "http://localhost")) for h in MANIFEST["host_permissions"])


def test_every_referenced_file_exists():
    names = [MANIFEST["background"]["service_worker"], MANIFEST["action"]["default_popup"]]
    for block in MANIFEST["content_scripts"]:
        names += block["js"]
    for name in names:
        assert (EXT / name).is_file(), name


def test_content_scripts_only_run_on_adapter_sites_not_everywhere():
    for block in MANIFEST["content_scripts"]:
        assert "<all_urls>" not in block["matches"] and "*://*/*" not in block["matches"]


def test_only_the_background_worker_talks_to_the_crm():
    for name in ("content.js", "popup.js"):
        assert "fetch(" not in (EXT / name).read_text(encoding="utf-8"), name
    assert "X-Extension-Token" in (EXT / "background.js").read_text(encoding="utf-8")


def test_no_dynamic_html_or_eval_and_no_secrets_in_code():
    for path in EXT.rglob("*.js"):
        text = path.read_text(encoding="utf-8")
        assert "innerHTML" not in text and "eval(" not in text, path.name
        assert not re.search(r"token\s*[:=]\s*['\"][A-Za-z0-9_-]{20,}", text), path.name


def test_adapter_registry_contract_documented_and_demo_registered():
    registry = (EXT / "adapters/registry.js").read_text(encoding="utf-8")
    for member in ("code", "providerType", "startUrl", "matches(url)", "fill(data)", "collect()"):
        assert member in registry
    assert "registerAdapter({" in (EXT / "adapters/demo.js").read_text(encoding="utf-8")
