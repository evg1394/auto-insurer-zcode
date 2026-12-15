"""The simplified case flow: universal stages, one next-action task, archive and startup hint."""
from pathlib import Path

from auto_insurer import api
from auto_insurer.services import automation
from auto_insurer.services.request_statuses import ACTIVE_STATUSES, STATUS_LABELS, TERMINAL_STATUSES

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def test_universal_stage_order_and_archive():
    assert list(STATUS_LABELS)[:7] == [
        "draft", "awaiting_documents", "calculating", "quote_sent", "underwriting",
        "awaiting_payment", "issued",
    ]
    assert TERMINAL_STATUSES == {"issued", "refused", "cancelled", "won"}
    assert set(ACTIVE_STATUSES) == set(STATUS_LABELS) - TERMINAL_STATUSES


def test_pipeline_has_seven_working_columns_and_an_archive():
    script = (WEB / "static" / "pipeline.js").read_text(encoding="utf-8")
    for label in ("Новая", "Документы", "Расчёт", "КП отправлено", "Андеррайтинг", "Оформление", "Полис оформлен"):
        assert f"label:'{label}'" in script, label
    assert "pipeline-archive" in script and "archiveStages" in script
    page = (WEB / "templates" / "pipeline.html").read_text(encoding="utf-8")
    assert 'id="pipeline-archive"' in page
    assert 'id="pipeline-task-modal"' in page


def test_next_request_task_endpoint_is_registered():
    paths = api.app.openapi()["paths"]
    assert "/api/requests/{request_id}/next-task" in paths
    assert "/api/requests/board" in paths
    task = automation.next_request_task
    assert callable(task)


def test_summary_shows_a_startup_banner():
    page = (WEB / "templates" / "summary.html").read_text(encoding="utf-8")
    assert "startup-banner" in page
    assert "Что сделать сейчас" in page
    assert "просрочено" in page and "продления" in page


def test_quick_paste_and_file_drop_are_wired():
    blocks = (WEB / "static" / "client-blocks.js").read_text(encoding="utf-8")
    assert "data-quick-paste" in blocks and "parseClipboard" in blocks
    assert "passport_series" in blocks and "birth_date" in blocks
    ocr = (WEB / "static" / "client-ocr.js").read_text(encoding="utf-8")
    assert "is-drop-target" in ocr and "dataTransfer" in ocr


def test_pipeline_task_modal_saves_the_date():
    script = (WEB / "static" / "pipeline.js").read_text(encoding="utf-8")
    assert "/next-task" in script
    assert "/schedule" in script
    assert "pipeline-task-due" in script


def test_pipeline_counts_issued_as_closed_and_columns_scroll():
    script = (WEB / "static" / "pipeline.js").read_text(encoding="utf-8")
    assert "finalStatuses = new Set(['issued'" in script
    assert "archiveStatuses" in script
    assert "ISSUED_PREVIEW = 10" in script and "ARCHIVE_PREVIEW = 12" in script
    assert "Все оформленные" in script and "/policies" in script
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert "max-height: calc(100vh - 400px)" in css
    assert "repeat(7, minmax(0, 1fr))" in css
    board = next(line for line in css.splitlines() if line.startswith(".pipeline-board {"))
    assert "overflow-y: hidden" in board
    dropzone = next(line for line in css.splitlines() if line.startswith(".pipeline-dropzone"))
    assert "overflow-y: auto" in dropzone


def test_request_form_can_find_or_create_a_vehicle():
    page = (WEB / "templates" / "request_modal.html").read_text(encoding="utf-8")
    for identifier in ("request-add-vehicle", "request-vehicle-modal", "request-vehicle-search",
                       "request-vehicle-results", "request-vehicle-new-form"):
        assert f'id="{identifier}"' in page, identifier
    script = (WEB / "static" / "request-ui.js").read_text(encoding="utf-8")
    assert "/api/vehicles/search" in script
    assert "/link" in script
    assert "/vehicles" in script and "createVehicleAndSelect" in script
    assert "renderVehicleSearchResults" in script


def test_quick_request_needs_only_a_client_and_a_type():
    page = (WEB / "templates" / "request_modal.html").read_text(encoding="utf-8")
    assert 'id="request-quick-save"' in page and "Быстрая заявка" in page
    script = (WEB / "static" / "request-ui.js").read_text(encoding="utf-8")
    start = script.index("async function quickSaveRequest")
    end = script.index("quickSaveButton?.addEventListener", start)
    block = script[start:end]
    assert "insurance_type" in block and "status: 'draft'" in block
    assert "start_date" not in block and "vehicle" not in block
    assert "Выберите клиента" in block
