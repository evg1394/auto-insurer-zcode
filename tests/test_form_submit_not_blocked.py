"""A `required` field inside a hidden block makes the browser silently refuse to submit the form
(the click on «Сохранить» / «Создать» appears to do nothing). Required fields must be visible,
or validated in JavaScript instead."""

from html.parser import HTMLParser
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "src/auto_insurer/web/templates"
VOID = {"input", "br", "img", "hr", "meta", "link"}


class _Scan(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack: list[bool] = []  # one entry per open element: is it `hidden`?
        self.in_form = 0
        self.offenders: list[str] = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        hidden = "hidden" in attributes
        if tag == "form":
            self.in_form += 1
        is_field = tag in ("input", "select", "textarea")
        if is_field and self.in_form and "required" in attributes and (hidden or any(self.stack)):
            self.offenders.append(attributes.get("id") or attributes.get("name") or tag)
        if tag not in VOID:
            self.stack.append(hidden)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag == "form":
            self.in_form = max(0, self.in_form - 1)
        if self.stack:
            self.stack.pop()


def test_request_modal_has_no_required_field_inside_a_hidden_block():
    scan = _Scan()
    scan.feed((TEMPLATES / "request_modal.html").read_text(encoding="utf-8"))
    assert scan.offenders == [], f"required fields hidden by default: {scan.offenders}"


def test_scanner_detects_the_bug_it_guards_against():
    scan = _Scan()
    scan.feed('<form><div hidden><label><input id="x" required></label></div></form>')
    assert scan.offenders == ["x"]
