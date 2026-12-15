"""Check GitHub Releases for a newer version at most once every two weeks.

The result is cached in data/update-check.json, so the UI can read it without blocking on the network.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import urllib.request
from datetime import UTC, datetime, timedelta

from ..paths import data_path
from ..version import __version__

CHECK_INTERVAL = timedelta(days=14)
RETRY_INTERVAL = timedelta(days=1)
RELEASES_API = "https://api.github.com/repos/evg1394/auto-insurer-zcode/releases/latest"
CACHE_FILE = data_path("update-check.json")
logger = logging.getLogger(__name__)
_lock = threading.Lock()


def version_tuple(value: str | None) -> tuple[int, ...]:
    match = re.search(r"(\d+(?:\.\d+)*)", value or "")
    if not match:
        return ()
    return tuple(int(part) for part in match.group(1).split("."))


def is_newer(latest: str | None, current: str = __version__) -> bool:
    left = version_tuple(latest)
    right = version_tuple(current)
    length = max(len(left), len(right))
    left = left + (0,) * (length - len(left))
    right = right + (0,) * (length - len(right))
    return left > right


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None


def _read_cache() -> dict[str, object]:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write_cache(payload: dict[str, object]) -> None:
    try:
        CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError as error:
        logger.warning("Could not write update cache: %s", type(error).__name__)


def _fetch_latest() -> tuple[str | None, str | None]:
    request = urllib.request.Request(
        RELEASES_API,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"AutoInsurer/{__version__}",
        },
    )
    with urllib.request.urlopen(request, timeout=5) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload.get("tag_name"), payload.get("html_url")


def _result(cache: dict[str, object]) -> dict[str, object]:
    latest = cache.get("latest") if isinstance(cache.get("latest"), str) else None
    return {
        "current": __version__,
        "latest": latest,
        "url": cache.get("url") if isinstance(cache.get("url"), str) else None,
        "checked_at": cache.get("checked_at"),
        "available": is_newer(latest),
    }


def check_for_update(*, force: bool = False, now: datetime | None = None) -> dict[str, object]:
    """Return the cached update status, refreshing the cache when it is stale."""
    current_time = now or datetime.now(UTC)
    with _lock:
        cache = _read_cache()
        checked_at = _parse_time(cache.get("checked_at") if isinstance(cache.get("checked_at"), str) else None)
        failed_at = _parse_time(cache.get("failed_at") if isinstance(cache.get("failed_at"), str) else None)
        if not force and checked_at is not None and current_time - checked_at < CHECK_INTERVAL:
            return _result(cache)
        if not force and failed_at is not None and current_time - failed_at < RETRY_INTERVAL:
            return _result(cache)
        try:
            latest, url = _fetch_latest()
            cache = {
                "checked_at": current_time.isoformat(),
                "latest": latest,
                "url": url,
                "failed_at": None,
            }
            _write_cache(cache)
        except Exception as error:  # noqa: BLE001 - an update check must never break the CRM
            logger.info("Update check failed: %s", type(error).__name__)
            cache["failed_at"] = current_time.isoformat()
            _write_cache(cache)
        return _result(cache)
