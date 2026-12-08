"""«Воронка»: each column keeps the nearest card on top, not the newest-created one."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "src/auto_insurer/web/static/pipeline.js"
TEMPLATE = ROOT / "src/auto_insurer/web/templates/pipeline.html"


def test_pipeline_sorts_cards_by_the_nearest_start_date():
    script = SCRIPT.read_text(encoding="utf-8")
    assert "function nearestKey(request)" in script
    assert "request.start_date || request.end_date || '9999-12-31'" in script
    assert "function byNearest(a, b)" in script
    assert ".filter(r => r.status === stage.id).sort(stage.id === 'issued' ? byLatest : byNearest)" in script


def test_pipeline_asset_version_is_bumped_for_the_new_sorting():
    assert "pipeline.js') }}?v=20261207-5" in TEMPLATE.read_text(encoding="utf-8")
