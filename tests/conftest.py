"""Shared fixtures: a TrueType font that can draw Cyrillic (Windows and Linux CI)."""
from pathlib import Path

import pytest

CANDIDATES = (
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)


MONO_CANDIDATES = (
    "C:/Windows/Fonts/consola.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/freefont/FreeMono.ttf",
    "/System/Library/Fonts/Supplemental/Courier New.ttf",
)


@pytest.fixture()
def mono_font_path() -> str:
    """A monospace font: the MRZ of a rendered document needs fixed-width characters."""
    for candidate in MONO_CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    pytest.skip("no monospace TrueType font found")


@pytest.fixture()
def cyrillic_font_path() -> str:
    """A font file for rendered test documents, or skip when the machine has none."""
    for candidate in CANDIDATES:
        if Path(candidate).is_file():
            return candidate
    pytest.skip("no TrueType font with Cyrillic support found")


@pytest.fixture(autouse=True)
def _ui_token():
    """Give every test a page token; protected API tests send it in the X-CRM-Token header."""
    from auto_insurer import api

    previous = getattr(api.app.state, "shutdown_token", None)
    api.app.state.shutdown_token = "test-token"
    yield
    api.app.state.shutdown_token = previous
