# AI / LLM foundation — design (stage 8)

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

Principle: **nothing leaves the computer unless the owner switches it on, and what leaves is
anonymised.** The CRM works fully without AI.

## Layers (built in this order)
1. **Local helpers, no AI, no network** — e.g. a ready-made message to the client with the offers
   (`services/client_messages.py`). Useful immediately and a safe baseline.
2. **Anonymiser** (`services/anonymizer.py`) — replaces personal data with labels before any text could
   go to an external model, and restores them in the answer. Known values (name, phone, e-mail,
   passport, address, VIN/plate) are registered explicitly; stray phones, e-mails, passport numbers,
   VINs and plates are caught by patterns. Mapping lives only in memory for one call.
3. **LLM provider through the integrations centre** (later; needs the owner's decision and key):
   off by default, a separate switch, a log of *what kind* of request was sent (never the content).
4. **MCP / agent access to the local API** (later): read-only first; any write needs explicit approval.

## Rules
- The model never receives raw personal data; documents/scans are never sent.
- The owner sees the exact anonymised text before the first real send (preview mode).
- Model output is a draft: it is never saved or sent to a client automatically.
- Failure or absence of the model never blocks any workflow.

## What the owner must decide before layer 3
Which provider, whether anonymised text may be sent at all, monthly budget.
