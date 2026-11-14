"""Internal values must not leak into the interface (the client list shows Russian labels)."""
from pathlib import Path

HTML = (Path(__file__).resolve().parents[1] / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")


def test_client_type_and_channels_are_translated():
    for label in ("Физическое лицо", "Юридическое лицо", "Телефон", "Telegram", "WhatsApp"):
        assert label in HTML
    assert "{{ contact.contact_type }}" not in HTML
    assert "else client.client_type }}" not in HTML
