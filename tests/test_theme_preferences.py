import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_theme_switcher_is_available_on_dashboard_and_clients():
    for name in ("index.html", "clients.html"):
        template = (ROOT / "src/auto_insurer/web/templates" / name).read_text(encoding="utf-8")
        assert 'data-theme-open' in template
        assert 'data-theme-panel' in template
        assert 'value="gloss"' in template
        assert '/theme.js' in template


def test_theme_preferences_persist_with_static_background_choices():
    script = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
    assert "auto-insurer-theme" in script
    assert "auto-insurer-accent" in script
    assert "auto-insurer-background" in script
    assert "data-background" in script
    assert "data-motion-choice" not in script


def test_gloss_theme_has_dark_glass_surfaces_and_static_motion_option():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ':root[data-theme="gloss"]' in css
    assert "backdrop-filter:blur(18px)" in css
    assert "@media(prefers-reduced-motion:reduce)" in css
    assert ':root[data-theme="gloss"][data-accent="mint"]' in css


def test_gloss_theme_uses_semantic_status_colors_without_relying_on_color_alone():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
    for tone in ("blue", "mint", "burgundy", "gold", "violet"):
        assert f'data-status-tone="{tone}"' in css
    assert "statusTones" in script
    assert "MutationObserver" in script


def test_client_directory_supports_persistent_table_and_card_views():
    template = (ROOT / "src/auto_insurer/web/templates/clients.html").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert 'data-client-view="table"' in template
    assert 'data-client-view="cards"' in template
    assert "auto-insurer-client-view" in script
    assert ':root[data-client-view="cards"] #clients-table' in css
    assert 'aria-pressed' in script


def test_pipeline_page_and_drag_drop_status_updates_are_wired():
    web = (ROOT / "src/auto_insurer/web.py").read_text(encoding="utf-8")
    template = (ROOT / "src/auto_insurer/web/templates/pipeline.html").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/pipeline.js").read_text(encoding="utf-8")
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert '@router.get("/pipeline"' in web
    assert 'data-pipeline-status' in template or 'pipeline-board' in template
    assert "dataTransfer" in script
    assert "method:'PUT'" in script
    assert "awaiting_decision" in script
    assert "pipeline-board" in css


def test_gloss_theme_keeps_form_text_readable_and_animated_background_visible():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert "--field-bg: #f4f7ff" in css
    assert "--field-text: #182238" in css
    assert "-webkit-text-fill-color: var(--field-text)" in css
    assert "gloss-drift-visible" in css
    assert "z-index: -1" in css
    assert "will-change: transform" in css


def test_gloss_theme_has_high_contrast_placeholders_and_focus_states():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert "--field-muted: #53627d" in css
    assert "outline: 2px solid rgba(102, 140, 255, .75)" in css
    assert "input::selection" in css
    assert "select option" in css


def test_gloss_final_overrides_keep_fields_contrasted_and_motion_layer_visible():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ':root[data-theme="gloss"] body::before { z-index: 0; }' in css
    assert ".modal .form-grid input:not([type=\"checkbox\"])" in css
    assert "-webkit-text-fill-color: #182238 !important" in css
    assert ".pipeline-search:focus-within" in css
    assert "#f3f6ff !important" in css


def test_pipeline_search_has_real_search_glyph_and_current_asset_version():
    template = (ROOT / "src/auto_insurer/web/templates/pipeline.html").read_text(encoding="utf-8")
    assert 'class="pipeline-search-icon"' in template
    assert '<span aria-hidden="true">?</span>' not in template
    assert "20261110-1" in template


def test_gloss_uses_static_selectable_backgrounds_without_animation():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    script = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
    for background in ("midnight", "aurora", "royal", "ember", "slate"):
        assert f'data-background="{background}"' in css
    assert "content: none !important" in css
    assert "animation: none !important" in css
    assert "auto-insurer-background" in script
    assert "data-motion-choice" not in script


def test_theme_settings_dialog_stays_fixed_and_task_fields_have_contrast():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ".theme-backdrop { position: fixed !important" in css
    assert '.theme-backdrop[hidden] { display: none !important; }' in css
    assert ".modal .detail-value" in css
    assert "-webkit-text-fill-color: #182238 !important" in css
    for name in ("index.html", "clients.html"):
        template = (ROOT / "src/auto_insurer/web/templates" / name).read_text(encoding="utf-8")
        assert 'data-background-choice' in template
        assert 'data-motion-choice' not in template


def test_theme_background_labels_are_utf8_and_only_shown_for_gloss():
    for name in ("index.html", "clients.html"):
        template = (ROOT / "src/auto_insurer/web/templates" / name).read_text(encoding="utf-8")
        assert "\u0421\u0442\u0430\u0442\u0438\u0447\u043d\u044b\u0439 \u0444\u043e\u043d" in template
        assert "\u0421\u0435\u0432\u0435\u0440\u043d\u043e\u0435 \u0441\u0438\u044f\u043d\u0438\u0435" in template
        assert "??????????" not in template
        assert "20261110-1" in template
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ':root[data-theme="standard"] .theme-setting:has([data-background-choice])' in css


def test_gloss_dashboard_attention_tasks_use_contrasting_text_and_surface():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert ':root[data-theme="gloss"] #task-list .task-item' in css
    assert 'color: #f3f6ff !important' in css
    assert 'color: #c1cce3 !important' in css


def test_pipeline_has_same_theme_controls_and_gear_as_other_pages():
    templates = ROOT / "src/auto_insurer/web/templates"
    pages = [(templates / name).read_text(encoding="utf-8") for name in ("index.html", "clients.html", "pipeline.html")]
    for page in pages:
        assert "data-theme-open" in page
        assert "data-theme-panel" in page
        assert "data-theme-choice" in page
        assert "data-background-choice" in page
        assert "20261110-1" in page
        assert "?" in page or "&#9881;" in page
        assert "data-motion-choice" not in page


def test_dark_polish_page_fields_and_board_do_not_widen_page():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert "Dark polish (gloss)" in css and ".global-client-search" in css
    assert ".pipeline-board { position: relative; }" in css  # sr-only labels must not widen the page
    assert ".pipeline-page > * { min-width: 0; }" in css


def test_sidebar_stays_on_screen_on_desktop_and_fork_brief_exists():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert "@media (min-width: 901px)" in css and "position: sticky; top: 0" in css
    assert (ROOT / "docs/FORK_BRIEF.md").read_text(encoding="utf-8").startswith("# ТЗ для агента")


def test_gloss_dialogs_use_dark_fields_with_light_text():
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    assert "Dark dialogs (gloss)" in css and ".modal-backdrop .modal .request-participant-data" in css


def test_gloss_dialog_surfaces_left_light_by_scripts_are_re_skinned():
    # Step 27: task-ui.js paints detail cards #f7f9fc and request-ui.js paints white option cards;
    # the theme panel is not a .modal, so the step-26 scope missed its selects.
    css = (ROOT / "src/auto_insurer/web/static/app.css").read_text(encoding="utf-8")
    section = css.split("/* Dark dialogs (gloss)")[1]
    for selector in (
        ".theme-panel select",
        ".task-detail-field",
        ".task-detail-label",
        ".request-vehicle-option",
        ".request-document-option",
        ".task-danger",
        ".request-summary",
    ):
        assert selector in section, f"{selector} is not re-skinned for the dark theme"
    assert "background: #f7f9fc" not in section
    assert "color: #9aa8c5" in section
    assert "-webkit-text-fill-color: #edf2ff" in section  # -webkit-text-fill-color wins over color


def test_static_asset_version_covers_dark_dialog_fixes():
    templates = ROOT / "src/auto_insurer/web/templates"
    versions = set()
    for name in ("index.html", "clients.html", "pipeline.html", "integrations.html"):
        page = (templates / name).read_text(encoding="utf-8")
        match = re.search(r"app\.css'\) \}\}\?v=([\w-]+)", page)
        assert match, f"{name} has no versioned app.css link"
        versions.add(match.group(1))
    assert len(versions) == 1, f"pages ask for different stylesheets: {versions}"
    assert versions.pop() >= "20261114-2"
