# Auto Insurer CRM — Architecture

## 1. Purpose

Auto Insurer CRM is a local, single-user Windows application for an insurance agent. The application is designed around the real insurance workflow rather than a generic CRM workflow.

Primary workflow:

Client → Request → Calculation attempts / Quotes → Client decision → Policy → Renewal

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
- local PostgreSQL storage;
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

The database stores metadata and a local path/reference; binary files are not embedded in PostgreSQL unless there is a specific future reason to do so.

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

The primary relational database is PostgreSQL, running locally on the Windows PC.

No Docker and no cloud-hosted database are required.

The installer/application setup should treat PostgreSQL as a managed local dependency so the user does not need to operate it manually.

The application should use a dedicated local application-data directory containing at least:

- PostgreSQL connection/configuration information;
- documents/attachments;
- backups;
- application configuration;
- logs.

The database must never be treated as the only copy of user documents.

## 9. n8n integration

The application will expose a local HTTP API, bound to localhost only by default.

Conceptually:

http://127.0.0.1:<port>/api/...

The API will support operations such as:

- create/find/update clients;
- create/update requests;
- read request data for automation;
- create tasks;
- record calculation results;
- create/update policies;
- create renewals;
- receive/emit automation events.

n8n remains an automation/orchestration layer. The CRM remains the system of record for its own domain data.

The CRM API is the preferred boundary for business operations. Direct PostgreSQL access from n8n may be used for carefully controlled reporting/integration cases, but n8n must not depend on internal table structure for core business workflows.

## 10. Browser automation boundary

Browser automation for insurance company and aggregator websites is a separate integration layer.

The core CRM must not depend on browser automation being available.

A future provider integration may:

1. read structured request data from the CRM;
2. open the provider website in a controlled browser session;
3. populate permitted fields;
4. pause for human review where appropriate;
5. record the result as a calculation attempt and/or quote.

Each provider integration should be isolated so that changes to one website do not destabilize the core CRM.

## 11. AI and semantic search

PostgreSQL is selected partly because the future AI layer may use PostgreSQL's vector capabilities through `pgvector`.

`pgvector` is not required for the first CRM MVP. The application should nevertheless keep the data and service boundaries compatible with adding embeddings and semantic search later.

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
- pgvector/RAG implementation.

These may be added only after the core workflow is stable.

## 14. Development principles

- Prefer simple local components over infrastructure-heavy solutions.
- Keep domain logic independent from UI and integrations.
- Keep provider-specific automation isolated.
- Preserve historical information rather than destructive overwrites.
- Make all important state changes traceable.
- Build the application incrementally and keep every step runnable.
- Use PostgreSQL capabilities deliberately where they simplify future n8n/AI integration.
- Do not introduce an external dependency when a small local implementation is sufficient.
