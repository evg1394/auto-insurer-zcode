"""Task rows keep a horizontal gutter from the block border in every theme."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
CSS = (WEB / "static/app.css").read_text(encoding="utf-8")


def test_task_row_has_a_horizontal_gutter():
    match = re.search(r"^\.task-item \{([^}]*)\}", CSS, re.MULTILINE)
    assert match, "no base .task-item rule"
    assert "padding: 12px 14px" in match.group(1)


def test_gloss_task_cards_keep_text_and_buttons_inside_the_border():
    block = CSS.split(':root[data-theme="gloss"] #task-list .task-item,')[1].split("}")[0]
    assert "border-radius: 11px" in block
    assert "padding: 12px 14px" in block


def test_task_directory_and_summary_rows_are_not_glued_to_the_edges():
    directory = re.search(r"^\.task-directory-item \{([^}]*)\}", CSS, re.MULTILINE)
    assert directory and "padding: 14px 16px" in directory.group(1)
    summary = re.search(r"^\.summary-page \.task-item \{([^}]*)\}", CSS, re.MULTILINE)
    assert summary and "padding: 12px 14px" in summary.group(1)


def test_home_inline_styles_do_not_remove_the_gutter():
    page = (WEB / "templates/index.html").read_text(encoding="utf-8")
    assert "padding:12px 0" not in page
    assert ".task-item{display:flex;gap:12px;align-items:center;padding:12px 14px" in page


def test_no_task_rule_has_zero_horizontal_padding():
    for line in CSS.splitlines():
        if ".task-item" in line and "padding: 12px 0" in line:
            raise AssertionError(f"task item without horizontal padding: {line}")
