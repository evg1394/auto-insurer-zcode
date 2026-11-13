"""The Pampadu adapter fills a practice copy of the form in real Chromium (never presses «Рассчитать»)."""
import pytest

pytest.importorskip("playwright.sync_api")
from playwright.sync_api import sync_playwright

from tests.e2e.test_extension_flow import EXTENSION


def _person(last, gender):
    return {
        "client_id": last, "client_type": "individual",
        "name": {"last_name": last, "first_name": "Иван", "middle_name": "Петрович",
                 "birth_date": "1990-05-17", "gender": gender},
        "identity": {"passport_series": "4512", "passport_number": "345678", "passport_issue_date": "2015-06-01"},
        "contacts": [{"type": "phone", "value": "+7 (912) 345-67-89"}, {"type": "email", "value": "a@b.ru"}],
        "addresses": [{"full_address": "г Москва, ул Ленина, д 5, кв 7", "is_current": True}],
        "driver_licenses": [{"is_current": True, "series": "99 09", "number": "123456", "issue_date": "2018-01-10",
                             "categories": [{"category": "B", "experience_start_date": "2012-03-04"}]}],
    }


def _snapshot():
    holder, wife = _person("Иванов", "M"), _person("Иванова", "F")
    return {
        "request": {"start_date": "2026-12-01", "product_data_json": {"usage_purpose": "personal", "driver_admission": "limited"}},
        "primary_client": holder,
        "participants": [{"role": "policyholder", "client": holder}, {"role": "owner", "client": holder},
                         {"role": "driver", "client": holder}, {"role": "driver", "client": wife}],
        "insured_objects": [{"vehicle": {"make": "Toyota", "model": "Camry", "year": 2018, "vin": "XTA210930Y2765432",
                                         "vehicle_category": "B", "sts_series": "99 99", "sts_number": "123456",
                                         "sts_issue_date": "2019-02-02"}}],
    }


def test_fills_practice_form_without_pressing_calculate():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto((EXTENSION / "dev/fake-pampadu.html").as_uri())
        page.add_script_tag(path=str(EXTENSION / "adapters/registry.js"))
        page.add_script_tag(path=str(EXTENSION / "adapters/pampadu.js"))
        page.evaluate("data => pampaduFillForm(data, document)", _snapshot())
        values = page.evaluate(
            "() => [...document.querySelectorAll('label')].map(l => "
            "[l.textContent.trim(), (document.getElementById(l.htmlFor)||{}).value]).filter(x => x[1])"
        )
        pairs = values
        values = {}
        for key, value in pairs:
            values.setdefault(key, value)  # first block wins: the policyholder
        surnames = [v for k, v in pairs if k == "Фамилия"]
        calc_pressed = page.evaluate("() => Boolean(window.calcPressed)")
        persons = page.evaluate("() => document.querySelectorAll('section[data-kind]').length")
        browser.close()
    assert calc_pressed is False
    assert values.get("Фамилия") == "Иванов" and values.get("Марка") == "Toyota"
    assert values.get("Категория авто") == "B" and values.get("Дата начала действия") == "01.12.2026"
    assert values.get("Tелефон") and values.get("E-mail") == "a@b.ru"
    assert surnames == ["Иванов", "Иванова"]
    assert persons == 2  # holder (also owner) + one driver (the wife); holder-as-driver is a checkbox
