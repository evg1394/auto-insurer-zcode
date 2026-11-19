"""Themes 3 «Тихий люкс» and 4 «Обсидиан и шампань»: palette, wiring, readability."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
TEMPLATES = WEB / "templates"
CSS = (WEB / "static/app.css").read_text(encoding="utf-8")
THEME_JS = (WEB / "static/theme.js").read_text(encoding="utf-8")
PAGES = [
    "index.html", "clients.html", "pipeline.html", "analytics.html", "tasks.html", "data.html",
    "integrations.html", "policies.html", "documents.html", "client_360.html", "request_page.html", "renewals.html", "import.html",
]


def _palette(theme: str) -> dict[str, str]:
    match = re.search(rf':root\[data-theme="{theme}"\]\s*\{{(.*?)\}}', CSS, re.DOTALL)
    assert match, f"no palette block for {theme}"
    pairs = re.findall(r"--([\w-]+):\s*([^;]+);", match.group(1))
    return {key: value.strip() for key, value in pairs}


def _luminance(color: str) -> float:
    value = color.lstrip("#")
    channels = [int(value[index:index + 2], 16) / 255 for index in (0, 2, 4)]
    channels = [
        channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4
        for channel in channels
    ]
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def _contrast(first: str, second: str) -> float:
    high, low = sorted((_luminance(first), _luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_both_themes_are_offered_on_every_page():
    for name in PAGES:
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert 'value="luxe"' in page, f"{name} has no «Тихий люкс» option"
        assert 'value="obsidian"' in page, f"{name} has no «Обсидиан и шампань» option"
        assert "Тема № 3 — Тихий люкс" in page
        assert "Тема № 4 — Обсидиан и шампань" in page
        assert "app.css') }}?v=20261119-11" in page


def test_quiet_luxe_palette_follows_the_owner_file():
    palette = _palette("luxe")
    assert palette["bg"] == "#f6f5f0"       # warm alabaster
    assert palette["surface"] == "#ffffff"  # white cards
    assert palette["text"] == "#1c1917"     # ink
    assert palette["accent"] == "#9a7b2c"   # bronze
    assert "color-scheme: light" in CSS.split(':root[data-theme="luxe"] {')[1][:120]


def test_obsidian_palette_follows_the_owner_file():
    palette = _palette("obsidian")
    assert palette["bg"] == "#0b0d10"       # obsidian
    assert palette["surface"] == "#13161c"
    assert palette["accent"] == "#d4af37"   # champagne gold
    assert "color-scheme: dark" in CSS.split(':root[data-theme="obsidian"] {')[1][:120]


def test_theme_script_marks_obsidian_as_a_dark_color_scheme():
    assert "['gloss','obsidian'].includes(theme.value)?'dark':'light'" in THEME_JS
    assert "auto-insurer-theme" in THEME_JS


def test_accent_and_background_pickers_are_hidden_for_fixed_palettes():
    for theme in ("luxe", "obsidian"):
        assert f':root[data-theme="{theme}"] .theme-setting:has([data-accent-choice])' in CSS
        assert f':root[data-theme="{theme}"] .theme-setting:has([data-background-choice])' in CSS
    assert ':root[data-theme="standard"] .theme-setting:has([data-background-choice])' in CSS


def test_quiet_luxe_text_stays_readable():
    palette = _palette("luxe")
    assert _contrast(palette["text"], palette["bg"]) >= 4.5
    assert _contrast(palette["muted"], palette["bg"]) >= 4.5
    assert _contrast(palette["link"], palette["bg"]) >= 4.5
    # Primary buttons use a bronze dark enough for white text.
    assert ":root[data-theme=\"luxe\"] .button-primary { color: #fffdf6; background: #7f6420; }" in CSS
    assert _contrast("#fffdf6", "#7f6420") >= 4.5


def test_obsidian_text_and_gold_buttons_stay_readable():
    palette = _palette("obsidian")
    assert _contrast(palette["text"], palette["bg"]) >= 4.5
    assert _contrast(palette["muted"], palette["bg"]) >= 4.5
    assert _contrast(palette["accent"], palette["surface"]) >= 4.5
    assert ':root[data-theme="obsidian"] .button-primary { color: #0b0d10; background: var(--accent); }' in CSS
    assert _contrast("#0b0d10", palette["accent"]) >= 4.5


def test_dark_theme_restyles_the_hardcoded_light_components():
    for selector in (
        ':root[data-theme="obsidian"] th',
        ':root[data-theme="obsidian"] td',
        ':root[data-theme="obsidian"] .modal-backdrop',
        ':root[data-theme="obsidian"] .theme-panel',
        ':root[data-theme="obsidian"] .document-current-tag',
        ':root[data-theme="obsidian"] .status-pill[data-tone="gold"]',
        ':is(:root[data-theme="luxe"], :root[data-theme="obsidian"]) .task-item',
    ):
        assert selector in CSS, f"{selector} is not re-skinned for «Обсидиан и шампань»"


def test_themes_use_no_external_assets_or_broken_text():
    for name in PAGES:
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "http://" not in page and "https://" not in page
        assert "????" not in page
    assert "url(http" not in CSS
