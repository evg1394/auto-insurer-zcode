"""Client list usability: names, contacts, actions and keyboard shortcuts."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
APP_JS = (ROOT / "src/auto_insurer/web/static/app.js").read_text(encoding="utf-8")
THEME_JS = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
CSS = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")


def test_organization_clients_show_their_name():
    # Before: a legal entity had an empty name cell, only «Юридическое лицо» underneath.
    assert "client.organization_name" in TEMPLATE
    assert "display_name" in TEMPLATE
    assert "Без имени" in TEMPLATE


def test_client_name_opens_the_card():
    assert 'class="client-name-button"' in TEMPLATE
    assert 'data-action="open"' in TEMPLATE
    assert ".client-name-button" in CSS


def test_dead_placeholder_actions_are_gone():
    assert "Раздел будет доступен" not in TEMPLATE
    assert 'class="client-actions"' in TEMPLATE
    for action in ("open", "task", "request"):
        assert f'data-action="{action}"' in TEMPLATE


def test_phone_and_email_fall_back_to_any_contact():
    # An insurance contact is preferred, but a client with only a communication phone is not blank.
    assert "insurance_phones or phones" in TEMPLATE
    assert "insurance_emails or emails" in TEMPLATE


def test_slash_focuses_search_and_escape_clears_it():
    assert "event.key==='/'" in APP_JS
    assert "search.focus()" in APP_JS
    assert "event.key==='Escape'" in APP_JS


def test_phone_width_defaults_to_the_card_layout():
    assert "max-width: 700px" in THEME_JS
    assert "narrowScreen ? 'cards' : 'table'" in THEME_JS
