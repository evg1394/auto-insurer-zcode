"""«About» page, license files and the donation link."""
from pathlib import Path

from fastapi.testclient import TestClient

from auto_insurer import api

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"
TEMPLATES = ROOT / "src/auto_insurer/web/templates"
DONATE_URL = "https://pay.cloudtips.ru/p/ae31c5ce"


def test_about_page_shows_license_and_donation():
    response = TestClient(api.app).get("/about")
    assert response.status_code == 200
    body = response.text
    assert "чашечкой кофе" in body
    assert DONATE_URL in body
    assert "/static/donate-qr.png" in body
    assert "MIT" in body and "THIRD-PARTY-LICENSES.txt" in body


def test_about_link_is_in_every_navigation():
    pages = sorted(TEMPLATES.glob("*.html"))
    for page in pages:
        text = page.read_text(encoding="utf-8-sig")
        if 'href="/help"' in text:
            assert 'href="/about"' in text, page.name


def test_license_and_funding_files_exist():
    license_text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert "MIT License" in license_text and "Copyright (c) 2026 evg1394" in license_text
    funding = (ROOT / "FUNDING.md").read_text(encoding="utf-8")
    assert DONATE_URL in funding
    third_party = (ROOT / "THIRD-PARTY-LICENSES.txt").read_text(encoding="utf-8")
    assert "pip-licenses" in third_party and "Jinja2" in third_party
    assert (STATIC / "donate-qr.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
