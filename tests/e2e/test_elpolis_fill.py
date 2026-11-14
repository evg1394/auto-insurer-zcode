"""The НЭП adapter fills a practice copy of the form in real Chromium (never presses «Рассчитать»)."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from tests.e2e.test_extension_flow import EXTENSION
from tests.e2e.test_pampadu_fill import _snapshot

VALUES_JS = "() => Object.fromEntries([...document.querySelectorAll('input[id]')].filter(i => i.offsetParent && i.type !== 'checkbox').map(i => [i.id, i.value]))"


def test_fills_practice_form_without_pressing_calculate():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto((EXTENSION / "dev/fake-elpolis.html").as_uri())
        page.add_script_tag(path=str(EXTENSION / "adapters/registry.js"))
        page.add_script_tag(path=str(EXTENSION / "adapters/elpolis.js"))
        missing = page.evaluate("async data => (await elpolisFillForm(data, document)).missing", _snapshot())
        values = page.evaluate(VALUES_JS)
        calc = page.evaluate("() => Boolean(window.calcPressed)")
        on = page.evaluate("() => [...document.querySelectorAll('button.on')].map(b => b.textContent)")
        owner_hidden = page.evaluate("() => document.getElementById('owner').classList.contains('hide')")
        drivers = page.evaluate("() => document.querySelectorAll('[data-driver]').length")
        banner = page.inner_text("#autoinsurer-banner")
        browser.close()
    assert calc is False
    assert values["Mark"] == "Toyota" and values["Model"] == "Camry" and values["VehicleYear"] == "2018"
    assert values["ContractBegin"] == "01.12.2026" and values["RegDoc__Series_and_Numder"] == "99 99 123456"
    assert values["tsIdentifierFieldValue"] == "XTA210930Y2765432" and values["RegNumber_0"] == ""
    assert values["Insurer__FIO"] == "Иванов Иван Петрович" and values["Insurer__DOB"] == "17.05.1990"
    assert values["insurer_series_and_number"] == "4512 345678" and values["Insurer__Email"] == "a@b.ru"
    assert owner_hidden is True  # owner = policyholder
    assert values["FullDriversInfo__1__FIO"] == "Иванова Иван Петрович" and drivers == 1
    assert values["FullDriversInfo__FullDriver__1__DOB"] == "17.05.1990"
    assert {"Физ. лицо", "B", "Личная", "VIN", "СТС", "М", "Ж"} <= set(on)
    assert "мощность двигателя (её нет в CRM)" in missing and "Не удалось заполнить" in banner
