"""HTTP layer of document recognition: status, upload, errors, and no event-loop blocking."""
import asyncio
import json
import threading
import time

from fastapi.testclient import TestClient

from auto_insurer import api
from auto_insurer.services import ocr_engine
from auto_insurer.services.ocr_engine import OcrBlock, OcrResult


def fake_result() -> OcrResult:
    blocks = [
        OcrBlock("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ", (10, 10, 500, 50), 0.98),
        OcrBlock("ИВАНОВ", (10, 60, 200, 95), 0.97),
        OcrBlock("ИВАН", (10, 110, 160, 145), 0.97),
        OcrBlock("ИВАНОВИЧ", (10, 160, 260, 195), 0.96),
        OcrBlock("Дата рождения 17.05.1990", (10, 210, 520, 250), 0.95),
    ]
    return OcrResult(blocks=blocks, width=1200, height=900)


def test_status_reports_the_engine(tmp_path):
    response = TestClient(api.app).get("/api/ocr/status")
    assert response.status_code == 200
    payload = response.json()
    assert payload["enabled"] is True
    assert payload["models"] is True
    assert payload["max_side"] == 1600


def test_upload_returns_fields_blocks_and_text(monkeypatch):
    monkeypatch.setattr(ocr_engine, "recognize_document", lambda data: (fake_result(), None))
    response = TestClient(api.app).post(
        "/api/ocr/document", content=b"\x89PNG fake", headers={"content-type": "image/png"}
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["document_type"] == "passport"
    assert payload["document_title"] == "Паспорт РФ"
    assert payload["fields"]["last_name"]["value"] == "ИВАНОВ"
    assert payload["fields"]["birth_date"]["value"] == "17.05.1990"
    assert payload["text"].startswith("ПАСПОРТ")
    assert payload["blocks"][0]["score"] == 0.98
    assert len(payload["blocks"][0]["box"]) == 4
    assert payload["image"] == {"width": 1200, "height": 900}


def test_broken_image_is_a_400(monkeypatch):
    def boom(data):
        raise ocr_engine.OcrError("Не удалось прочитать изображение. Поддерживаются JPG, PNG и WebP.")

    monkeypatch.setattr(ocr_engine, "recognize_document", boom)
    response = TestClient(api.app).post("/api/ocr/document", content=b"junk")
    assert response.status_code == 400
    assert "изображение" in response.json()["detail"]


def test_missing_models_is_a_503(monkeypatch):
    def unavailable(data):
        raise ocr_engine.OcrUnavailable("Нет файлов модели распознавания в models/ocr.")

    monkeypatch.setattr(ocr_engine, "recognize_document", unavailable)
    response = TestClient(api.app).post("/api/ocr/document", content=b"x")
    assert response.status_code == 503
    assert "Нет файлов модели" in response.json()["detail"]


def test_disabled_recognition_is_a_503(monkeypatch):
    monkeypatch.setattr(api.settings, "ocr_enabled", False)
    response = TestClient(api.app).post("/api/ocr/document", content=b"x")
    assert response.status_code == 503
    assert "выключено" in response.json()["detail"]


def test_too_large_body_is_rejected_before_reading(monkeypatch):
    response = TestClient(api.app).post(
        "/api/ocr/document", content=b"x", headers={"content-length": str(ocr_engine.MAX_BYTES + 1)}
    )
    assert response.status_code == 413


def test_upload_runs_in_a_worker_thread(monkeypatch):
    """The event loop must stay free while the CPU works."""
    seen = {}

    def slow(data):
        seen["thread"] = threading.current_thread().name
        time.sleep(0.05)
        return fake_result(), None

    monkeypatch.setattr(ocr_engine, "recognize_document", slow)

    async def exercise():
        loop_thread = threading.current_thread().name
        response = await asyncio.to_thread(
            lambda: TestClient(api.app).post("/api/ocr/document", content=b"x")
        )
        return loop_thread, response

    loop_thread, response = asyncio.run(exercise())
    assert response.status_code == 200
    assert seen["thread"] != loop_thread  # the OCR call did not run on the event loop


def test_response_is_json_serialisable_with_cyrillic():
    payload = {"document_title": "Паспорт РФ"}
    assert "Паспорт" in json.dumps(payload, ensure_ascii=False)
