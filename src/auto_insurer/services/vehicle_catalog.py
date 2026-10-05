from __future__ import annotations

import json
from time import monotonic
from urllib.error import URLError
from urllib.request import Request, urlopen

CATALOG_URL = "https://api.cars-base.ru/full"
CACHE_TTL_SECONDS = 24 * 60 * 60
REQUEST_TIMEOUT_SECONDS = 30

_cache: tuple[float, list[dict]] | None = None


class VehicleCatalogUnavailable(RuntimeError):
    """Raised when the external vehicle catalog cannot be loaded."""


def _normalize_catalog(payload: object) -> list[dict]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise TypeError("Некорректный формат каталога автомобилей.")

    catalog: list[dict] = []
    for mark in payload["data"]:
        if not isinstance(mark, dict):
            continue
        mark_id = str(mark.get("id") or "").strip()
        name = str(mark.get("name") or "").strip()
        cyrillic_name = str(mark.get("cyrillic_name") or "").strip()
        if not mark_id or not name:
            continue

        models: list[dict] = []
        raw_models = mark.get("models")
        if isinstance(raw_models, list):
            for model in raw_models:
                if not isinstance(model, dict):
                    continue
                model_id = str(model.get("id") or "").strip()
                model_name = str(model.get("name") or "").strip()
                model_cyrillic_name = str(model.get("cyrillic_name") or "").strip()
                if not model_id or not model_name:
                    continue
                models.append(
                    {
                        "id": model_id,
                        "name": model_name,
                        "cyrillic_name": model_cyrillic_name or None,
                    }
                )

        models.sort(key=lambda item: (item["name"].casefold(), item["id"]))
        catalog.append(
            {
                "id": mark_id,
                "name": name,
                "cyrillic_name": cyrillic_name or None,
                "models": models,
            }
        )

    catalog.sort(key=lambda item: (item["name"].casefold(), item["id"]))
    if not catalog:
        raise ValueError("Каталог автомобилей пуст.")

    return catalog


def get_vehicle_catalog() -> list[dict]:
    global _cache

    now = monotonic()
    if _cache is not None and now - _cache[0] < CACHE_TTL_SECONDS:
        return _cache[1]

    request = Request(
        CATALOG_URL,
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "User-Agent": "AutoInsurerCRM/0.1",
        },
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload_bytes = response.read()
            payload = json.loads(payload_bytes.decode("utf-8-sig"))
        catalog = _normalize_catalog(payload)
    except (URLError, TimeoutError, OSError, ValueError, TypeError, json.JSONDecodeError) as error:
        if _cache is not None:
            return _cache[1]
        raise VehicleCatalogUnavailable(
            "Не удалось получить каталог марок и моделей через локальный сервер CRM. "
            "Марку и модель можно ввести вручную."
        ) from error

    _cache = (now, catalog)
    return catalog
