"""Request stages do not create automatic tasks."""
from pathlib import Path

from auto_insurer.services import automation, task_directory

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"


def test_automation_has_no_request_stage_tasks():
    assert not hasattr(automation, "REQUEST_STAGE_ACTIONS")
    assert not hasattr(automation, "sync_request_task")
    assert not hasattr(automation, "next_request_task")


def test_task_types_do_not_mention_requests():
    assert "request" not in task_directory.TYPE_LABELS
    assert all(value != "request" for value, _ in task_directory.TYPE_OPTIONS)


def test_request_ui_and_pipeline_have_no_auto_stage_task_ui():
    request_ui = (WEB / "static/request-ui.js").read_text(encoding="utf-8")
    assert "data-complete-request-task" not in request_ui
    assert "task.task_type==='request'" not in request_ui
    pipeline = (WEB / "static/pipeline.js").read_text(encoding="utf-8")
    assert "/next-task" not in pipeline
    page = (WEB / "templates/pipeline.html").read_text(encoding="utf-8")
    assert "pipeline-task-modal" not in page


def test_old_auto_tasks_are_deleted_by_migration():
    migration = (ROOT / "alembic/versions/0002_remove_request_stage_tasks.py").read_text(encoding="utf-8")
    assert "DELETE FROM tasks WHERE task_type = 'request'" in migration
