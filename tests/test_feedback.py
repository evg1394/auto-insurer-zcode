"""Feedback: a plain external Yandex form link, no CRM-side service."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
FORM_URL = "https://forms.yandex.ru/u/6b250de6aeb3520efceac0bf"


def test_every_page_loads_the_floating_feedback_link():
    for template in sorted((WEB / "templates").glob("*.html")):
        if template.name == "request_modal.html" or template.name.startswith("print_"):
            continue
        page = template.read_text(encoding="utf-8")
        assert "/feedback.js" in page, template.name


def test_feedback_script_is_a_plain_yandex_form_link():
    script = (WEB / "static" / "feedback.js").read_text(encoding="utf-8")
    assert FORM_URL in script
    assert "Обратная связь" in script
    assert "Сообщить об ошибке / Предложить идею" in script
    assert "feedback-panel" in script and "aria-expanded" in script
    assert "icon.textContent = '!'" in script
    assert "noopener noreferrer" in script
    assert "_blank" in script
    assert "innerHTML" not in script


def test_help_and_about_pages_have_explicit_feedback_buttons():
    for name in ("help.html", "about.html"):
        page = (WEB / "templates" / name).read_text(encoding="utf-8")
        assert FORM_URL in page, name
        assert "Обратная связь" in page, name
        assert "Сообщить об ошибке / Предложить идею" in page, name


def test_feedback_button_has_styles():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    for selector in (
        ".feedback-fab",
        ".feedback-fab:hover",
        ".feedback-fab-icon",
        ".feedback-fab-hint",
        ".feedback-panel",
    ):
        assert selector in css, selector
