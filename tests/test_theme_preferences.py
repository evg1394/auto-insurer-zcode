from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_theme_switcher_is_available_on_dashboard_and_clients():
    for name in ("index.html", "clients.html"):
        template = (ROOT / "src/auto_insurer/web/templates" / name).read_text(encoding="utf-8")
        assert 'data-theme-open' in template
        assert 'data-theme-panel' in template
        assert 'value="gloss"' in template
        assert '/theme.js' in template


def test_theme_preferences_persist_and_respect_reduced_motion():
    script = (ROOT / "src/auto_insurer/web/static/theme.js").read_text(encoding="utf-8")
    assert "auto-insurer-theme" in script
    assert "auto-insurer-accent" in script
    assert "auto-insurer-motion" in script
    assert "prefers-reduced-motion: reduce" in script
    assert "data-motion" in script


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
