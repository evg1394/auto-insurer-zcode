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


def test_pampadu_site_is_limited_to_its_own_origin_and_matches_manifest():
    manifest = MANIFEST
    entries = [c for c in manifest["content_scripts"] if "https://agents.pampadu.ru/*" in c["matches"]]
    assert len(entries) == 1 and entries[0]["matches"] == ["https://agents.pampadu.ru/*"]
    assert "adapters/pampadu.js" in entries[0]["js"] and "adapters/demo.js" not in entries[0]["js"]
    source = (EXT / "adapters/pampadu.js").read_text(encoding="utf-8")
    assert "const ORIGIN = 'https://agents.pampadu.ru'" in source and "origin: ORIGIN" in source


def test_adapter_never_presses_calculate_or_check_buttons():
    source = (EXT / "adapters/pampadu.js").read_text(encoding="utf-8")
    assert "clickButton(doc, 'Рассчитать" not in source and "clickButton(doc, 'Проверить" not in source


def test_recon_hides_personal_labels():
    source = (EXT / "recon.js").read_text(encoding="utf-8")
    assert "[скрыто]" in source and "@" in source


def test_elpolis_site_is_limited_to_its_own_origin_and_never_presses_dangerous_buttons():
    entries = [c for c in MANIFEST["content_scripts"] if "https://el-polis.ru/*" in c["matches"]]
    assert len(entries) == 1 and entries[0]["matches"] == ["https://el-polis.ru/*"]
    assert "adapters/elpolis.js" in entries[0]["js"] and "adapters/demo.js" not in entries[0]["js"]
    source = (EXT / "adapters/elpolis.js").read_text(encoding="utf-8")
    for label in ("Рассчитать", "Сохранить черновик", "Очистить", "Найти", "Автозаполнение полей", "Проверить КБМ"):
        assert "clickButtonByLabel(doc, '" + label not in source
    assert "const ORIGIN = 'https://el-polis.ru'" in source


def test_parked_adapter_is_not_ticked_by_default():
    assert "defaultSelected: false" in (EXT / "adapters/pampadu.js").read_text(encoding="utf-8")
