"""Integrations centre: registry of external services, switches and stored credentials."""
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import IntegrationSetting
from .secrets import SecretError, decrypt_secret, encrypt_secret


@dataclass(frozen=True)
class ProviderSpec:
    title: str
    needs_secret: bool = True
    default_enabled: bool = True
    generated: bool = False  # the secret is a pairing code created by the CRM, not typed in
    hidden: bool = False  # kept for tests/connectors but not shown on the Интеграции page


SPECS: dict[str, ProviderSpec] = {
    "dadata": ProviderSpec("DaData — подсказки адресов и подразделений"),
    "demo_insurer": ProviderSpec(
        "Демо-страховая — тестовые расчёты (вымышленные цены, ничего не отправляется наружу)",
        needs_secret=False,
        default_enabled=False,
        hidden=True,
    ),
    "automation": ProviderSpec(
        "Автоматизация — n8n и другие локальные сценарии (API-токен)",
        generated=True,
    ),
    "auto_renewal_task": ProviderSpec(
        "Автозадача: продление полиса (создаётся при записи полиса)",
        needs_secret=False,
    ),
    "auto_follow_up_task": ProviderSpec(
        "Автозадача: узнать решение клиента (после передачи предложения)",
        needs_secret=False,
    ),
}
PROVIDERS: dict[str, str] = {code: spec.title for code, spec in SPECS.items()}


class UnknownProvider(ValueError):
    pass


@dataclass(frozen=True)
class Credentials:
    enabled: bool
    secret: str | None
    needs_secret: bool = True

    @property
    def configured(self) -> bool:
        return bool(self.secret) or not self.needs_secret

    @property
    def available(self) -> bool:
        return bool(self.enabled and self.configured)


def _check_provider(provider: str) -> None:
    if provider not in PROVIDERS:
        raise UnknownProvider(provider)


def _env_credentials(provider: str) -> Credentials:
    settings = get_settings()
    if provider == "dadata":
        return Credentials(settings.dadata_enabled, settings.dadata_api_key or None, True)
    spec = SPECS[provider]
    return Credentials(spec.default_enabled, None, spec.needs_secret)


def resolve_credentials(session: Session, provider: str) -> Credentials:
    """Database value wins over `.env`; a broken secret falls back to `.env`, never raises."""
    _check_provider(provider)
    env = _env_credentials(provider)
    row = session.get(IntegrationSetting, provider)
    if row is None:
        return env
    secret = env.secret
    if row.secret_encrypted:
        try:
            secret = decrypt_secret(row.secret_encrypted) or env.secret
        except SecretError:
            secret = env.secret
    return Credentials(row.enabled, secret, env.needs_secret)


def _public_view(session: Session, provider: str) -> dict[str, object]:
    row = session.get(IntegrationSetting, provider)
    creds = resolve_credentials(session, provider)
    return {
        "provider": provider,
        "title": PROVIDERS[provider],
        "enabled": creds.enabled,
        "configured": creds.configured,
        "needs_secret": creds.needs_secret,
        "generated_secret": SPECS[provider].generated,
        "available": creds.available,
        "secret_source": "database" if row and row.secret_encrypted else ("env" if creds.secret else None),
        "last_check_at": row.last_check_at.isoformat() if row and row.last_check_at else None,
        "last_check_ok": row.last_check_ok if row else None,
        "last_check_message": row.last_check_message if row else None,
    }


def list_integrations(session: Session) -> list[dict[str, object]]:
    return [
        _public_view(session, provider)
        for provider, spec in SPECS.items()
        if not spec.hidden
    ]


def get_integration(session: Session, provider: str) -> dict[str, object]:
    _check_provider(provider)
    return _public_view(session, provider)


def _row(session: Session, provider: str) -> IntegrationSetting:
    row = session.get(IntegrationSetting, provider)
    if row is None:
        row = IntegrationSetting(provider=provider, enabled=_env_credentials(provider).enabled, config={})
        session.add(row)
    return row


def update_integration(
    session: Session, provider: str, *, enabled: bool | None = None, secret: str | None = None
) -> dict[str, object]:
    """Empty/None secret keeps the stored one; use `clear_secret` to remove it."""
    _check_provider(provider)
    row = _row(session, provider)
    if enabled is not None:
        row.enabled = enabled
    cleaned = (secret or "").strip()
    if cleaned:
        row.secret_encrypted = encrypt_secret(cleaned)
    row.updated_at = datetime.now(UTC)
    session.commit()
    return _public_view(session, provider)


def is_generated(provider: str) -> bool:
    _check_provider(provider)
    return SPECS[provider].generated


def clear_secret(session: Session, provider: str) -> dict[str, object]:
    _check_provider(provider)
    row = _row(session, provider)
    row.secret_encrypted = None
    row.updated_at = datetime.now(UTC)
    session.commit()
    return _public_view(session, provider)


def record_check(session: Session, provider: str, ok: bool, message: str) -> dict[str, object]:
    _check_provider(provider)
    row = _row(session, provider)
    row.last_check_at = datetime.now(UTC)
    row.last_check_ok = ok
    row.last_check_message = message[:300]
    session.commit()
    return _public_view(session, provider)


def run_check(session: Session, provider: str) -> dict[str, object]:
    """Run the provider diagnostic and store its result."""
    _check_provider(provider)
    from . import dadata  # local import: the adapter imports this module for `Credentials`

    creds = resolve_credentials(session, provider)
    if provider == "dadata":
        ok, message = dadata.check_connection(creds)
    else:
        ok, message = (True, "Готово к работе.") if creds.available else (False, "Интеграция выключена.")
    return record_check(session, provider, ok, message)
