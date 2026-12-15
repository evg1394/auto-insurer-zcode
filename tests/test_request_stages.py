"""The request stage vocabulary: Новая → Документы → Расчёт → КП отправлено → … → Полис оформлен."""
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from auto_insurer.schemas import InsuranceRequestUpdate
from auto_insurer.services.dashboard import ACTIVE_STAGES
from auto_insurer.services.request_statuses import ACTIVE_STATUSES, STATUS_LABELS, TERMINAL_STATUSES

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/auto_insurer"
OLD_CODES = ("awaiting_decision", "offer_sent", "data_collection", "issuance")


def test_stage_list_matches_the_owner_vocabulary():
    assert list(STATUS_LABELS) == [
        "draft", "awaiting_documents", "calculating", "quote_sent", "underwriting",
        "awaiting_payment", "issued", "refused", "cancelled", "won",
    ]
    assert STATUS_LABELS["draft"] == "Новая"
    assert STATUS_LABELS["awaiting_documents"] == "Документы"
    assert STATUS_LABELS["calculating"] == "Расчёт"
    assert STATUS_LABELS["quote_sent"] == "КП отправлено"
    assert STATUS_LABELS["underwriting"] == "Андеррайтинг"
    assert STATUS_LABELS["awaiting_payment"] == "Оформление"
    assert STATUS_LABELS["issued"] == "Полис оформлен"
    assert STATUS_LABELS["refused"] == "Отказ"
    assert STATUS_LABELS["cancelled"] == "Отмена"
    assert STATUS_LABELS["won"] == "Выиграна"
    assert ACTIVE_STATUSES == tuple(STATUS_LABELS)[:6]
    assert TERMINAL_STATUSES == {"issued", "refused", "cancelled", "won"}


def test_schema_accepts_new_stages_and_rejects_the_old_codes():
    for status in STATUS_LABELS:
        assert InsuranceRequestUpdate(insurance_type="osago", status=status).status == status
    for old in OLD_CODES:
        with pytest.raises(ValidationError):
            InsuranceRequestUpdate(insurance_type="osago", status=old)


def test_no_old_status_code_is_used_at_runtime():
    files = list(SRC.rglob("*.py")) + list((SRC / "web" / "static").glob("*.js")) + list(
        (SRC / "web" / "templates").glob("*.html")
    )
    for path in files:
        text = path.read_text(encoding="utf-8")
        for old in OLD_CODES:
            assert not re.search(rf"['\"]{old}['\"]", text), f"{path} still uses the old status {old}"


def test_migration_rewrites_requests_and_history():
    migration = (ROOT / "alembic/versions/0035_request_stages.py").read_text(encoding="utf-8")
    for old, new in (
        ("new", "draft"),
        ("data_collection", "awaiting_documents"),
        ("calculation", "calculating"),
        ("offer_sent", "awaiting_payment"),
        ("awaiting_decision", "awaiting_payment"),
        ("issuance", "awaiting_payment"),
    ):
        assert f"WHEN '{old}' THEN '{new}'" in migration
    assert "request_status_history" in migration and "from_status" in migration and "to_status" in migration


def test_dashboard_and_pipeline_show_the_new_stages():
    assert [status for status, _ in ACTIVE_STAGES] == list(ACTIVE_STATUSES)
    assert [label for _, label in ACTIVE_STAGES] == [
        "Новые", "Документы", "Расчёт", "КП отправлено", "Андеррайтинг", "Оформление",
    ]
    pipeline = (SRC / "web/static/pipeline.js").read_text(encoding="utf-8")
    for status, label in zip(
        ACTIVE_STATUSES,
        ("Новая", "Документы", "Расчёт", "КП отправлено", "Андеррайтинг", "Оформление"),
    ):
        assert f"id:'{status}',label:'{label}'" in pipeline
    assert "label:'Отказ'" in pipeline and "label:'Отмена'" in pipeline


def test_request_and_client_views_use_the_new_labels():
    request_ui = (SRC / "web/static/request-ui.js").read_text(encoding="utf-8")
    workspace = (SRC / "web/static/client-workspace.js").read_text(encoding="utf-8")
    theme = (SRC / "web/static/theme.js").read_text(encoding="utf-8")
    for text in (request_ui, workspace, theme):
        assert "Оформление" in text and "Отказ" in text
    assert "quote_sent: 'КП отправлено'" in request_ui
    assert "underwriting: 'Андеррайтинг'" in request_ui
    assert "issued: 'Полис оформлен'" in request_ui
