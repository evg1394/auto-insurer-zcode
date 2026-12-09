# Integrations centre — design (stage 4)

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

Goal: one place in the CRM to see, enable/disable and diagnose every external service
(DaData now; insurer APIs, LLM/MCP later) without editing `.env` by hand.

## Rules (from the technical specification)

1. **Manual entry always works.** A disabled, unconfigured or failing integration never blocks saving
   or editing data; the UI falls back to plain inputs.
2. **No secrets in source, git, logs, API responses or browser JavaScript.** The API only reports
   whether a secret is set (`has_secret: true`), never the value.
3. **No personal data in logs.** Log provider, operation, duration, outcome class — not queries or payloads.
4. **No duplicate paid calls.** Adapters may cache identical requests for a short time.
5. Every call has a timeout (4 s default) and one error class: `IntegrationUnavailable`.

## Storage

Table `integration_settings` (one row per provider):

| column | meaning |
|---|---|
| `provider` (PK) | `dadata`, later `osago_xxx`, `llm`… |
| `enabled` | bool, default true |
| `config` | JSONB, non-secret options |
| `secret_encrypted` | text, Fernet token (nullable) |
| `updated_at` | timestamp |
| `last_check_at`, `last_check_ok`, `last_check_message` | result of the latest diagnostic |

Secrets are encrypted with Fernet (`cryptography`). The key comes from `AUTO_INSURER_SECRET_KEY`
or, if absent, from a locally generated key file `data/secret.key` (git-ignored, created with
restrictive permissions). Losing the key means secrets must be re-entered — never data loss.

Precedence when reading a credential: database value → `.env` value (backward compatible with the
current `AUTO_INSURER_DADATA_API_KEY`).

## Adapter contract

```
class Integration:
    provider: str
    title: str
    def is_available(settings) -> bool     # enabled and configured
    def check(settings) -> CheckResult     # cheap diagnostic call, never raises
```

`services/integrations.py` holds the registry, resolves effective settings (DB over `.env`) and
runs diagnostics. `services/dadata.py` asks the registry for the key and enabled flag instead of
reading `get_settings()` directly.

## API

- `GET  /api/integrations` — list providers: title, enabled, configured, available, last check.
- `PUT  /api/integrations/{provider}` — `{enabled?, secret?}`; empty secret keeps the current one.
- `DELETE /api/integrations/{provider}/secret` — clear the stored key.
- `POST /api/integrations/{provider}/check` — run diagnostic, store result.
Existing `/api/integrations/dadata/*` routes stay unchanged.

## UI

Page `/settings/integrations` (link from the header): a card per provider with an on/off switch,
a password-type key field (write-only), «Проверить» button and the last check result.

## Steps

7a design + wishlist (this file) → 7b crypto + model + migration + service → 7c API → 7d UI →
7e DaData uses the registry; outage indication. Each step is merged separately.
