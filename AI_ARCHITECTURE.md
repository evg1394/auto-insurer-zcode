# AI Assistant / Agent Layer

> **Проектный документ по опциональному ИИ.** В текущей поставке LLM не включена.

## Purpose

The CRM may optionally provide an AI assistant/agent. AI is an additional capability, not a requirement for normal CRM operation.

The core CRM must remain fully usable when no AI provider is configured.

## Design principles

- AI never becomes the system of record.
- AI accesses CRM data through controlled application services/API, not direct SQL access.
- Provider-specific AI integrations are isolated behind a common interface.
- Critical actions require explicit user confirmation.
- The application should support cloud AI providers without requiring a local LLM.
- A future local LLM can be added without changing the CRM domain model.

## AI provider abstraction

The CRM should define an internal AI provider interface conceptually similar to:

- `chat()`
- `generate_text()`
- `structured_output()`
- `tool_calling()`

Possible providers may include cloud APIs or a future local model. The concrete provider is selected in application settings.

## Context access

The assistant may receive structured context from the CRM, for example:

- client profile;
- related clients;
- requests;
- request participants and roles;
- insured objects;
- documents metadata;
- calculation attempts;
- quotes;
- policies;
- renewals;
- tasks;
- communication history.

Document binary content should not automatically be exposed to an AI provider. Access to document contents will be an explicit capability and may require additional confirmation/configuration.

## Tool-based interaction

The AI assistant should interact with the CRM through safe application functions rather than arbitrary database operations.

Initial conceptual tools:

- `find_clients`
- `get_client`
- `get_client_history`
- `get_request`
- `list_requests`
- `get_policy`
- `list_renewals`
- `list_tasks`
- `create_task`
- `update_request_status`
- `create_message_draft`
- `create_note`
- `get_calculation_results`

Tool permissions should be separated into read and write capabilities.

## Permission levels

### Level 1 — Read-only assistant

The AI can search, summarize, compare, and explain CRM data.

Examples:

- "Что сейчас происходит по Иванову?"
- "Какие ОСАГО заканчиваются в ближайшие 14 дней?"
- "Покажи историю водительских удостоверений Иванова."

### Level 2 — Assistant with controlled writes

The AI may create non-critical CRM records after user confirmation.

Examples:

- create a task;
- create a message draft;
- add a note;
- update a non-critical status.

### Level 3 — Agentic automation

The AI may coordinate multi-step workflows using approved tools and automation services.

Examples:

- inspect a request;
- identify missing information;
- prepare a calculation workflow;
- collect results from supported automation integrations;
- summarize offers.

Financially or legally significant final actions remain human-confirmed unless explicitly designed otherwise in a later version.

## n8n relationship

n8n and the AI assistant may use the same CRM application API.

CRM = system of record.
n8n = deterministic automation/orchestration.
AI = reasoning, search, summarization, drafting, and optional agentic coordination.

Example:

Client message → n8n creates request → AI summarizes missing data → agent reviews → n8n/browser automation performs calculation → CRM stores results → AI prepares comparison → agent selects offer.

## User interface

The first UI does not need a full chat product. A contextual assistant panel is preferred.

Example context:

`Client → Ivanov Ivan`

The assistant sees the selected client's relevant data and can answer questions without requiring the user to manually copy context into a prompt.

A global chat/search mode may be added later.

## Privacy and data boundaries

The application should make the AI data boundary explicit in settings.

Possible controls:

- AI enabled/disabled;
- selected provider/model;
- API credentials;
- allow client data;
- allow request data;
- allow policy data;
- allow communication history;
- allow document text/content;
- allow write actions;
- require confirmation for every write.

Secrets must not be stored in ordinary CRM records or sent to GitHub.

## MVP boundary

AI will not be implemented in the first functional CRM milestone. The architecture only reserves the interfaces and API boundaries needed to add it later without restructuring the application.
