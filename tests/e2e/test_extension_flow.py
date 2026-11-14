"""End-to-end: the real extension in real Chromium fills a practice page and delivers prices to the CRM.

Skipped automatically when Playwright/Chromium is not installed (e.g. in CI).
Run locally:  python -m pytest tests/e2e -q
"""
import http.server
import socketserver
import threading
import time
from pathlib import Path
from uuid import uuid4

import pytest

pytest.importorskip("playwright.sync_api")
import uvicorn
from playwright.sync_api import sync_playwright

from auto_insurer import api, config
from auto_insurer.db import get_session
from auto_insurer.services import browser_extension as ext

ROOT = Path(__file__).resolve().parents[2]
EXTENSION = ROOT / "extension"
DEV = EXTENSION / "dev"


class FakeSession:
    def __init__(self):
        self.rows = {}

    def get(self, model, key):
        return self.rows.get(key)

    def add(self, row):
        self.rows[row.provider] = row

    def commit(self):
        pass


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DEV), **kwargs)

    def log_message(self, *args):
        pass


def _wait_until(condition, seconds=30):
    # Extension pages forbid string evaluation (CSP), so poll from Python instead.
    deadline = time.time() + seconds
    while time.time() < deadline:
        if condition():
            return True
        time.sleep(0.3)
    return False


def _serve_forever(server):
    threading.Thread(target=server.serve_forever, daemon=True).start()


def test_extension_fills_page_and_delivers_offers(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_INSURER_SECRET_KEY_FILE", str(tmp_path / "k.key"))
    config.get_settings.cache_clear()
    session = FakeSession()
    api.app.dependency_overrides[get_session] = lambda: session
    request_id = str(uuid4())
    received = []
    snapshot = {"primary_client": {
        "name": {"last_name": "Иванов", "first_name": "Иван", "birth_date": "1990-05-17"},
        "identity": {"passport_series": "4512", "passport_number": "345678"},
    }}
    monkeypatch.setattr(ext, "list_open_requests", lambda s, limit=30: [
        {"id": request_id, "title": "ОСАГО Тест", "client_name": "Иванов Иван", "insurance_type": "osago", "status": "new"}])
    monkeypatch.setattr(ext, "get_job", lambda s, r: {"request_id": str(r), "snapshot_id": "s1", "version": 1, "data": snapshot})
    monkeypatch.setattr(ext, "submit_results", lambda s, r, p: received.append(p) or {"quotes": len(p.offers)})

    crm = uvicorn.Server(uvicorn.Config(api.app, host="127.0.0.1", port=8765, log_level="error"))
    threading.Thread(target=crm.run, daemon=True).start()
    socketserver.TCPServer.allow_reuse_address = True
    page_server = socketserver.TCPServer(("127.0.0.1", 8799), QuietHandler)
    _serve_forever(page_server)
    time.sleep(1.5)
    try:
        import httpx

        token = httpx.post("http://127.0.0.1:8765/api/integrations/browser_extension/token").json()["token"]
        with sync_playwright() as playwright:
            context = playwright.chromium.launch_persistent_context(
                str(tmp_path / "profile"), headless=False,
                args=["--headless=new", f"--disable-extensions-except={EXTENSION}", f"--load-extension={EXTENSION}"],
            )
            try:
                worker = context.service_workers[0] if context.service_workers else context.wait_for_event("serviceworker")
                extension_id = worker.url.split("/")[2]
                worker.evaluate("t => chrome.storage.local.set({crmUrl: 'http://127.0.0.1:8765', token: t})", token)
                popup = context.new_page()
                popup.goto(f"chrome-extension://{extension_id}/popup.html")
                assert _wait_until(lambda: popup.locator("#request").input_value() != "")
                assert "Иванов Иван" in popup.inner_text("#request")
                for code in ("pampadu", "elpolis"):  # this test is about the practice page only
                    popup.uncheck(f"#adapters input[value={code}]")
                popup.click("#run")
                assert _wait_until(lambda: "Открыто вкладок: 1" in popup.inner_text("#status"))
                assert _wait_until(lambda: bool(received)), "the extension never delivered results"
                result = received[0]
                assert result.provider_code == "demo_page" and result.error is None
                assert [(o.insurer_name, float(o.premium_amount)) for o in result.offers] == [
                    ("Демо-Альфа", 8450.5), ("Демо-Бета", 9100.0)]
                fake = next(p for p in context.pages if "fake-insurer" in p.url)
                assert fake.input_value("#last-name") == "Иванов" and fake.input_value("#passport") == "4512 345678"
            finally:
                context.close()
    finally:
        crm.should_exit = True
        page_server.shutdown()
        api.app.dependency_overrides.clear()
        config.get_settings.cache_clear()


def test_recon_describes_fields_without_values(tmp_path):
    page_server = socketserver.TCPServer(("127.0.0.1", 8798), QuietHandler)
    _serve_forever(page_server)
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            page = browser.new_page()
            page.goto("http://127.0.0.1:8798/fake-insurer.html")
            page.fill("#last-name", "СЕКРЕТНАЯ-ФАМИЛИЯ")
            page.add_script_tag(path=str(EXTENSION / "recon.js"))
            result = page.evaluate("describePage(document)")
            browser.close()
    finally:
        page_server.shutdown()
    labels = {f["id"]: f["label"] for f in result["fields"] if f["id"]}
    assert labels["last-name"] == "Фамилия" and labels["passport"] == "Паспорт"
    assert "СЕКРЕТНАЯ" not in str(result) and result["page"].endswith("/fake-insurer.html")
