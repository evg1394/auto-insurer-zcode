# Auto Insurer CRM — Architecture

## 1. Purpose

Auto Insurer CRM is a local, single-user Windows application for an insurance agent. The application is designed around the real insurance workflow rather than a generic CRM workflow.

Primary workflow:

Client → Task «policy issue» → Calculation attempts / Quotes → Client decision → Policy → Renewal

Since 0.3.0 the interface exposes one «Task» concept: policy-issue tasks (the former requests) and simple
tasks (renewal, call, greeting, other). Policy-issue tasks are still stored in the `requests` tables and
simple tasks in `tasks`; the stage board is a view inside the Tasks section.

The application is local-first. Client and insurance data must remain on the local PC unless the user explicitly connects an external service. n8n is an integration and automation layer, not the primary data store.

## 2. Initial product scope

The first product version should support:

- clients and contact details;
- related clients (for example family members) without making a family a separate business entity;
- insurance requests;
- insured objects;
- participants and their roles in a request/policy;
- documents and local file references;
- insurance companies and aggregators;
- calculation attempts and quotes;
- policies;
- renewals;
- tasks;
- communication history;
- change/history tracking;
- local storage (SQLite WAL);
- a local HTTP API for n8n;
- backup and restore.

The first release is single-user. No authentication, roles, permissions, or multi-user server infrastructure are required.

## 3. Core domain model

### Client

A person or organization that can participate in one or more insurance processes.

A client is independent from a policy or request. A client may have many requests and policies.

Family members or related people remain separate clients. Relationships between clients are represented explicitly.

### Client relationship

Represents a relationship between two clients, for example:

- spouse;
- parent/child;
- family member;
- colleague;
- other custom relationship.

A relationship is informational and does not merge clients into a single entity.

### Request

A concrete insurance need or customer case. A request is not a policy and may end without a policy being issued.

Examples:

- ОСАГО calculation request;
- КАСКО request;
- mortgage insurance request;
- travel insurance request.

A request may have multiple insured objects, participants, documents, calculation attempts, quotes, and tasks.

### Insured object

An object or subject being insured. The model must be flexible because different products have different objects.

Examples:

- vehicle;
- real estate property;
- travel;
- other insurance subject.

Product-specific attributes may initially be stored as structured JSON while the domain is being validated. Stable, frequently queried attributes can later be promoted to dedicated fields/tables.

### Participant

A client or other person/entity participating in a request or policy with a specific role.

Roles must not be hard-coded as a single client field because one request can contain multiple people with different roles.

Potential roles include:

- owner / property owner;
- policyholder / страхователь;
- driver;
- insured person / застрахованный;
- beneficiary / выгодоприобретатель;
- borrower / заёмщик;
- co-borrower / созаёмщик;
- other product-specific roles.

The same client may have different roles in different requests.

### Provider

An insurance company or aggregator through which a calculation or policy operation is performed.

Provider types:

- insurance company;
- aggregator.

Provider records will later contain integration/browser-automation configuration where applicable.

### Calculation attempt

A concrete attempt to obtain a result from one provider.

This is separate from a quote because an attempt can fail technically, be rejected, or produce a quote.

Examples:

- provider returned technical error;
- provider rejected the risk;
- quote successfully received.

### Quote

A successful insurance offer returned by a provider as part of a request.

A request can have multiple quotes. One quote can later be selected, rejected, or expire.

### Policy

An issued insurance contract. A policy normally originates from a selected quote, but the model should not assume that every policy was created from an automated quote.

Policies contain validity dates and provider information and serve as the source for renewal planning.

### Renewal

A planned renewal process attached to an existing policy. A renewal may create a new request when calculation begins.

Renewal is a first-class entity because renewal work is a major part of the agent's workflow and must be tracked independently of generic tasks.

### Task

An actionable item for the agent. Tasks may relate to clients, requests, policies, or renewals.

Tasks are operational records, not the primary representation of insurance lifecycle state.

### Document

A file associated with a client, request, insured object, policy, or another relevant entity.

The database stores metadata and a local path/reference; binary files are not embedded in the database unless there is a specific future reason to do so.

### Communication

A record of inbound/outbound customer communication, initially supporting Telegram, MAX, and WhatsApp as integration points where technically available.

Communication records should preserve channel, direction, timestamp, external identifier, and message content where appropriate.

## 4. Historical data

Historical values are important. Client information must not simply be overwritten when a document or personal detail changes.

Examples:

- previous driving licence data may be useful for a future calculation;
- old passport details may be required to understand a previously issued policy;
- previous addresses or vehicle data may matter for historical context.

The architecture therefore requires an auditable history mechanism. The initial implementation may use append-only history/event records rather than full temporal tables for every entity.

## 5. Suggested logical entities

Initial database entities:

- clients
- client_contacts
- client_relationships
- requests
- insured_objects
- request_participants
- policies / policy_participants
- providers
- calculation_attempts
- quotes
- renewals
- tasks
- documents
- communications
- events / audit_history

The exact physical schema is documented separately in `DATA_MODEL.md`.

## 6. Request lifecycle

This is a local, single-agent CRM, so requests use **one universal funnel** for every insurance type; the
product is a field inside the request, not a separate funnel. The working stages are:

Новая → Документы → Расчёт → КП отправлено → Андеррайтинг → Оформление → Полис оформлен

The order is not enforced: for ОСАГО the calculation may come before the documents, for КАСКО and ипотека the
documents come first. Refusal and cancellation are outcomes, not columns: they move the request to the archive.
The single source of the status codes and labels is `src/auto_insurer/services/request_statuses.py`.

Each open request has at most one automatic «next action» task, chosen by its stage; a stage change updates that
task rather than creating a second one.

## 7. Policy and renewal lifecycle

A policy has its own lifecycle and validity period.

A renewal is created from an existing policy and may progress through:

Planned → Calculation due → Calculation in progress → Offer sent → Awaiting decision → Renewed / Client refused / Failed

When renewal requires a new insurance request, the renewal stores a reference to that request.

## 8. Local storage

The relational database is SQLite (WAL), stored as a local file on the Windows PC.

No Docker and no cloud-hosted database are required.

`launcher.py` links the chosen data folder and applies the SQLite schema with Alembic. The user chooses a
data folder; the installer creates a junction `{app}\data` to it.

The application uses a dedicated local application-data directory containing at least:

- database file (SQLite);
- documents/attachments;
- backups;
- application configuration;
- logs (`launcher.log`, `app.log`).

The database must never be treated as the only copy of user documents.

## 9. n8n integration

The CRM exposes a local HTTP API, bound to localhost only by default:

http://127.0.0.1:8898/api/...

The API supports operations such as:

- create/find/update clients;
- create/update requests and their statuses;
- read request data for automation;
- create tasks;
- read calculation results and policies;
- create/update policies and renewals;
- receive/emit automation events (`/api/automation/events`, `/api/automation/daily`,
  `/api/automation/renewals`, `/api/automation/tasks/overdue`).

n8n is **not bundled** with the CRM. It is installed separately at the user's choice; the CRM only provides
the API token and documentation. n8n remains an automation/orchestration layer, not the CRM data store.

A local n8n can call the API on localhost. A remote n8n must send the automation API token in every
`/api/*` request; the web UI, maintenance, integration settings and backup restore remain local-only,
while `/api/backup.json` and `/api/backup.zip` are available to a remote n8n with that token. Do not expose
the UI port directly; use a VPN or HTTPS tunnel for remote access.

The CRM API is the preferred boundary for business operations. Direct database access from n8n is not
supported for core workflows.

## 10. Browser automation boundary (removed)

The browser extension and PySide6 UI were removed on 2026-12-03. Browser automation of insurer/aggregator
websites is no longer part of the project; integrations with insurers are API-only when keys and documentation
appear.

## 11. AI and semantic search

The future AI layer may add vector search later; it is not part of the current build.

Vector search is not required for the first CRM MVP. The application should nevertheless keep the data and service boundaries compatible with adding embeddings and semantic search later.

Potential future uses include:

- semantic search across CRM notes and communication history;
- finding similar historical insurance cases;
- retrieving relevant historical client context;
- RAG context for the AI assistant.

AI access remains mediated by application services/API rather than direct unrestricted database access.

## 12. Documents

The existing Mail.ru cloud archive remains an external archive during the initial development phase. It must not be treated as the authoritative client/policy database.

The local CRM will maintain explicit document metadata and associations. Import/synchronization from Mail.ru can be considered later.

## 13. Non-goals for the first MVP

Do not initially implement:

- multi-user access;
- cloud hosting;
- Docker;
- local LLM infrastructure;
- OCR pipeline;
- full replacement of every WireCRM feature;
- automatic unattended insurance purchases;
- complex analytics;
- mobile application;
- semantic search/RAG implementation.

These may be added only after the core workflow is stable.

## 14. Development principles

- Prefer simple local components over infrastructure-heavy solutions.
- Keep domain logic independent from UI and integrations.
- Keep provider-specific automation isolated.
- Preserve historical information rather than destructive overwrites.
- Make all important state changes traceable.
- Build the application incrementally and keep every step runnable.
- Use database capabilities deliberately where they simplify future n8n/AI integration.
- Do not introduce an external dependency when a small local implementation is sufficient.
