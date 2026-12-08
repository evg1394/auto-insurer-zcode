"""Premium themes: palettes, wiring, readability and the sidebar exit button."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "src/auto_insurer/web"
TEMPLATES = WEB / "templates"
CSS = (WEB / "static/app.css").read_text(encoding="utf-8")
THEME_JS = (WEB / "static/theme.js").read_text(encoding="utf-8")
PAGES = [
    "index.html", "clients.html", "pipeline.html", "analytics.html", "tasks.html", "data.html",
    "integrations.html", "policies.html", "documents.html", "client_360.html", "request_page.html",
    "renewals.html", "import.html", "calendar.html", "reasons.html", "summary.html",
    "templates.html",
]
DARK_GROUP = (
    ':is(:root[data-theme="luxe"], :root[data-theme="obsidian"], '
    ':root[data-theme="deep-emerald"], :root[data-theme="carbon-blue"])'
)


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


def test_all_four_premium_themes_are_offered_on_every_page():
    for name in PAGES:
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        for value, label in (
            ("luxe", "Тема № 3 — Тихий люкс"),
            ("obsidian", "Тема № 4 — Обсидиан и шампань"),
            ("deep-emerald", "Тема № 5 — Deep Emerald"),
            ("carbon-blue", "Тема № 6 — Carbon &amp; Electric Blue"),
        ):
            assert f'value="{value}"' in page, f"{name} has no {value} option"
            assert label in page, f"{name} has no label {label}"
        assert "app.css') }}?v=20261207-17" in page


def test_quiet_luxe_palette_follows_the_owner_file():
    palette = _palette("luxe")
    assert palette["bg"] == "#f6f5f0"
    assert palette["surface"] == "#ffffff"
    assert palette["text"] == "#1c1917"
    assert palette["accent"] == "#9a7b2c"
    assert "color-scheme: light" in CSS.split(':root[data-theme="luxe"] {')[1][:120]


def test_obsidian_palette_follows_the_owner_file():
    palette = _palette("obsidian")
    assert palette["bg"] == "#0b0d10"
    assert palette["surface"] == "#13161c"
    assert palette["accent"] == "#d4af37"
    assert "color-scheme: dark" in CSS.split(':root[data-theme="obsidian"] {')[1][:120]


def test_deep_emerald_palette_follows_the_owner_file():
    palette = _palette("deep-emerald")
    assert palette["bg"] == "#060b09"
    assert palette["surface"] == "#0f1a16"
    assert palette["surface-soft"] == "#15241e"
    assert palette["text"] == "#ecfdf5"
    assert palette["accent"] == "#10b981"
    assert "color-scheme: dark" in CSS.split(':root[data-theme="deep-emerald"] {')[1][:120]


def test_carbon_blue_palette_follows_the_owner_file():
    palette = _palette("carbon-blue")
    assert palette["bg"] == "#080a0f"
    assert palette["surface"] == "#121620"
    assert palette["text"] == "#f8fafc"
    assert palette["accent"] == "#3b82f6"
    assert "color-scheme: dark" in CSS.split(':root[data-theme="carbon-blue"] {')[1][:120]


def test_theme_script_marks_all_dark_themes_as_dark_color_schemes():
    assert (
        "['gloss','obsidian','deep-emerald','carbon-blue'].includes(theme.value)?'dark':'light'"
        in THEME_JS
    )
    assert "auto-insurer-theme" in THEME_JS


def test_accent_and_background_pickers_are_hidden_for_fixed_palettes():
    for theme in ("luxe", "obsidian", "deep-emerald", "carbon-blue"):
        assert f':root[data-theme="{theme}"] .theme-setting:has([data-accent-choice])' in CSS
        assert f':root[data-theme="{theme}"] .theme-setting:has([data-background-choice])' in CSS
    assert ':root[data-theme="standard"] .theme-setting:has([data-background-choice])' in CSS


def test_quiet_luxe_text_stays_readable():
    palette = _palette("luxe")
    assert _contrast(palette["text"], palette["bg"]) >= 4.5
    assert _contrast(palette["muted"], palette["bg"]) >= 4.5
    assert _contrast(palette["link"], palette["bg"]) >= 4.5
    assert ":root[data-theme=\"luxe\"] .button-primary { color: #fffdf6; background: #7f6420; }" in CSS
    assert _contrast("#fffdf6", "#7f6420") >= 4.5


def test_obsidian_text_and_gold_buttons_stay_readable():
    palette = _palette("obsidian")
    assert _contrast(palette["text"], palette["bg"]) >= 4.5
    assert _contrast(palette["muted"], palette["bg"]) >= 4.5
    assert _contrast(palette["accent"], palette["surface"]) >= 4.5
    assert ':root[data-theme="obsidian"] .button-primary { color: #0b0d10; background: var(--accent); }' in CSS
    assert _contrast("#0b0d10", palette["accent"]) >= 4.5


def test_new_themes_text_and_buttons_stay_readable():
    emerald = _palette("deep-emerald")
    carbon = _palette("carbon-blue")
    for palette in (emerald, carbon):
        assert _contrast(palette["text"], palette["bg"]) >= 4.5
        assert _contrast(palette["muted"], palette["bg"]) >= 4.5
        assert _contrast(palette["accent"], palette["surface"]) >= 4.5
    assert ':root[data-theme="deep-emerald"] .button-primary { color: #04130d; background: var(--accent); }' in CSS
    assert _contrast("#04130d", emerald["accent"]) >= 4.5
    assert (
        ':root[data-theme="carbon-blue"] .button-primary { color: #ffffff; background: #2563eb; }'
        in CSS
    )
    assert _contrast("#ffffff", "#2563eb") >= 4.5


def test_dark_theme_restyles_the_hardcoded_light_components():
    for selector in (
        ':root[data-theme="obsidian"] th',
        ':root[data-theme="obsidian"] td',
        ':root[data-theme="obsidian"] .modal-backdrop',
        ':root[data-theme="obsidian"] .theme-panel',
        ':root[data-theme="obsidian"] .document-current-tag',
        ':root[data-theme="obsidian"] .status-pill[data-tone="gold"]',
        f'{DARK_GROUP} .task-item',
    ):
        assert selector in CSS, f"{selector} is not re-skinned"


def test_sidebar_exit_button_is_readable_in_every_dark_theme():
    # «Тихий люкс» had a dark muted exit label on a dark sidebar.
    assert ':root[data-theme="luxe"] .sidebar-footer { opacity: 1; color: #ece7dc; }' in CSS
    assert ':root[data-theme="luxe"] .exit-button { color: #d8cbb4; }' in CSS
    assert _contrast("#d8cbb4", "#211e1a") >= 4.5
    for theme in ("obsidian", "deep-emerald", "carbon-blue"):
        assert (
            ':is(:root[data-theme="obsidian"], :root[data-theme="deep-emerald"], '
            ':root[data-theme="carbon-blue"]) .exit-button { color: var(--sidebar-text); }'
            in CSS
        )
        assert theme in CSS
    assert _contrast(_palette("obsidian")["sidebar-text"], _palette("obsidian")["sidebar"]) >= 4.5
    assert _contrast(_palette("deep-emerald")["sidebar-text"], _palette("deep-emerald")["sidebar"]) >= 4.5
    assert _contrast(_palette("carbon-blue")["sidebar-text"], _palette("carbon-blue")["sidebar"]) >= 4.5


def test_themes_use_no_external_assets_or_broken_text():
    for name in PAGES:
        page = (TEMPLATES / name).read_text(encoding="utf-8")
        assert "http://" not in page and "https://" not in page
        assert "????" not in page
    assert "url(http" not in CSS

def test_gloss_keeps_the_injected_task_hover_dark():
    """task-ui.js injects .task-clickable:hover with a light background for the light theme;
    gloss must override it, or task titles blend into the hovered row."""
    script = (WEB / "static/task-ui.js").read_text(encoding="utf-8")
    assert ".task-clickable:hover{background:#f6f8fb}" in script  # the injected light rule is still there
    assert ':root[data-theme="gloss"] .task-clickable:hover' in CSS
    assert "rgba(102, 140, 255, .1)" in CSS
