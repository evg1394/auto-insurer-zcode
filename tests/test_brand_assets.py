"""Brand icon wiring: favicon, sidebar logo and the packaged application icon."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"
TEMPLATES = ROOT / "src/auto_insurer/web/templates"


def test_brand_assets_exist_and_are_valid():
    assert (STATIC / "logo.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    for icon in (STATIC / "favicon.ico", ROOT / "packaging/app.ico"):
        assert icon.read_bytes()[:4] == b"\x00\x00\x01\x00", icon


def test_every_page_has_a_favicon_and_the_sidebar_logo():
    pages = sorted(TEMPLATES.glob("*.html"))
    with_head = [p for p in pages if "</head>" in p.read_text(encoding="utf-8-sig")]
    assert with_head
    for page in with_head:
        assert "favicon.ico" in page.read_text(encoding="utf-8-sig"), page.name
    branded = [p for p in pages if "brand-mark" in p.read_text(encoding="utf-8-sig")]
    assert len(branded) >= 18
    for page in branded:
        text = page.read_text(encoding="utf-8-sig")
        assert "logo.png" in text and 'alt="Auto Insurer"' in text, page.name
