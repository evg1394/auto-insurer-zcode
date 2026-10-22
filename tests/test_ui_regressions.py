from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_request_ui_binds_save_handler():
    source = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "form.addEventListener('submit', saveRequest);" in source


def test_global_request_refreshes_insurance_contacts():
    source = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "await prepareNewRequestForClient(clientId);" in source
    assert "syncInsuranceContactsFromPolicyholder(true);" in source


def test_client_save_assigns_passport_fields():
    source = (ROOT / "src/auto_insurer/services/clients.py").read_text(encoding="utf-8")
    for field in (
        "passport_series",
        "passport_number",
        "passport_issue_date",
        "passport_issued_by",
        "passport_department_code",
    ):
        assert f"client.{field} = data.{field}" in source


def test_request_linked_task_button_uses_its_own_task_id():
    source = (ROOT / "src/auto_insurer/web/static/request-ui.js").read_text(encoding="utf-8")
    assert "window.openTaskDetails(button.dataset.openLinkedTask);" in source
    assert "window.openTaskDetails(task.id);" not in source
