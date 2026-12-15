"""Resolve the private data folder (SQLite database, scans, backups, import temp files).

The packaged launcher passes the chosen folder in ``AUTO_INSURER_DATA_DIR``. Absolute paths let the app
write directly into that folder instead of going through a junction in the program folder: Windows can
reject such writes for a lower-integrity process as an untrusted mount point.
"""
from __future__ import annotations

from pathlib import Path

from .config import get_settings


def data_dir() -> Path:
    raw = Path(get_settings().data_dir).expanduser()
    if not raw.is_absolute():
        raw = Path.cwd() / raw
    return raw.resolve()


def data_path(*parts: str) -> Path:
    return data_dir().joinpath(*parts)
