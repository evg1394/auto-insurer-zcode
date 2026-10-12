"""Optional server-side DaData adapter; CRM remains usable without credentials."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..config import get_settings

BASE_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest"


class DaDataUnavailable(RuntimeError):
    pass


def _suggest(endpoint: str, query: str, count: int = 5) -> list[dict]:
    settings = get_settings()
    if not settings.dadata_enabled or not settings.dadata_api_key:
        return []
    payload = json.dumps({"query": query, "count": count}).encode("utf-8")
    request = Request(
        f"{BASE_URL}/{endpoint}",
        data=payload,
        headers={
            "Authorization": f"Token {settings.dadata_api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=4) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        raise DaDataUnavailable("Сервис подсказок временно недоступен.") from error
    return body.get("suggestions", [])


def suggest_addresses(query: str, count: int = 5) -> list[dict]:
    return _suggest("address", query, count)


def suggest_fms_units(query: str, count: int = 5) -> list[dict]:
    return _suggest("fms_unit", query, count)
