"""Optional server-side DaData adapter; CRM remains usable without credentials."""
import json
import logging
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from ..config import get_settings
from .integrations import Credentials

logger = logging.getLogger(__name__)
BASE_URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/suggest"


class DaDataUnavailable(RuntimeError):
    pass


def _suggest(
    endpoint: str, query: str, count: int = 5, credentials: Credentials | None = None
) -> list[dict]:
    if credentials is None:
        settings = get_settings()
        credentials = Credentials(settings.dadata_enabled, settings.dadata_api_key or None)
    if not credentials.available:
        return []
    payload = json.dumps({"query": query, "count": count}).encode("utf-8")
    request = Request(
        f"{BASE_URL}/{endpoint}",
        data=payload,
        headers={
            "Authorization": f"Token {credentials.secret}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=4) as response:
            body = json.loads(response.read().decode("utf-8"))
    except (HTTPError, URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
        # Log only the error class: never the query (personal data) or the key.
        logger.warning("DaData request failed: %s", type(error).__name__)
        raise DaDataUnavailable("Сервис подсказок временно недоступен.") from error
    return body.get("suggestions", [])


def suggest_addresses(
    query: str, count: int = 5, credentials: Credentials | None = None
) -> list[dict]:
    return _suggest("address", query, count, credentials)


def suggest_fms_units(
    query: str, count: int = 5, credentials: Credentials | None = None
) -> list[dict]:
    return _suggest("fms_unit", query, count, credentials)


def suggest_countries(
    query: str, count: int = 10, credentials: Credentials | None = None
) -> list[dict]:
    return _suggest("country", query, count, credentials)


def check_connection(credentials: Credentials) -> tuple[bool, str]:
    """Cheap diagnostic call; never raises and never includes the key in the message."""
    if not credentials.enabled:
        return False, "Интеграция выключена."
    if not credentials.secret:
        return False, "Ключ не задан."
    try:
        _suggest("address", "Москва", 1, credentials)
    except DaDataUnavailable:
        return False, "Сервис недоступен или ключ не принят."
    return True, "Соединение работает."
