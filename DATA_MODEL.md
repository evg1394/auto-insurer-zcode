# Auto Insurer CRM — Data Model

## 1. Database principles

The first implementation uses SQLite and a normalized relational core with JSON fields only where product-specific structure is not yet stable.

Principles:

- Every table has a stable primary key (`id`).
- Timestamps are stored as UTC ISO-8601 text initially.
- Foreign keys are enabled.
- Deletion should normally be soft or prevented when historical records depend on the entity.
- Historical business data must remain understandable after client data changes.
- Files are stored outside SQLite; the database stores metadata and local paths.

## 2. Core tables

### `clients`

Represents a person or organization.

Fields:

- `id` — PK
- `client_type` — `person` / `organization`
- `last_name`
- `first_name`
- `middle_name`
- `birth_date`
- `organization_name`
- `tax_id` — optional
- `comment`
- `created_at`
- `updated_at`
- `archived_at` — nullable

A client is never deleted merely because they are no longer active.

### `client_contacts`

Contact channels for a client.

- `id` — PK
- `client_id` — FK → `clients.id`
- `contact_type` — phone/email/telegram/max/whatsapp/other
- `value`
- `is_primary`
- `comment`
- `created_at`
- `archived_at`

### `client_relationships`

Relationships between separate client records.

- `id` — PK
- `client_id`
- `related_client_id`
- `relationship_type`
- `comment`
- `created_at`
- `ended_at`

A family is therefore a network of related clients, not a separate client entity.

## 3. Insurance requests

### `requests`

The central operational case.

- `id` — PK
- `client_id` — primary/requesting client
- `insurance_type` — osago/kasko/mortgage/accident/travel/property/dms/etc.
- `status`
- `source` — telegram/max/whatsapp/phone/email/manual/renewal/etc.
- `title`
- `comment`
- `created_at`
- `updated_at`
- `closed_at`

A request may exist without a resulting policy.

### `insured_objects`

A reusable object/subject that may participate in insurance cases.

- `id` — PK
- `object_type` — vehicle/property/travel/other
- `name`
- `data_json`
- `created_at`
- `updated_at`
- `archived_at`

The initial implementation uses `data_json` for product-specific attributes. Stable fields can later be normalized.

### `request_objects`

Many-to-many relationship between requests and insured objects.

- `request_id` — FK
- `insured_object_id` — FK
- `role` — optional contextual role
- composite PK (`request_id`, `insured_object_id`)

## 4. Participants and roles

### `request_participants`

Links clients to a request with one or more insurance-specific roles.

- `id` — PK
- `request_id` — FK
- `client_id` — FK
- `role` — owner/policyholder/driver/insured/beneficiary/borrower/co_borrower/other
- `role_data_json` — optional role-specific information
- `is_primary`
- `created_at`
- `ended_at`

A client may occur multiple times in different requests and may have different roles.

A future validation layer may restrict which roles are valid for each insurance type.

## 5. Providers and calculations

### `providers`

Insurance companies and aggregators.

- `id` — PK
- `provider_type` — `insurer` / `aggregator`
- `name`
- `website`
- `enabled`
- `settings_json`
- `created_at`
- `updated_at`

### `calculation_attempts`

Every attempt to calculate through a provider.

- `id` — PK
- `request_id` — FK
- `provider_id` — FK
- `status` — pending/success/rejected/error/cancelled
- `started_at`
- `finished_at`
- `error_code`
- `error_message`
- `raw_result_json`

This preserves failed attempts instead of losing operational history.

### `quotes`

Successful offers.

- `id` — PK
- `request_id` — FK
- `calculation_attempt_id` — FK
- `provider_id` — FK
- `status` — available/selected/rejected/expired
- `premium`
- `currency`
- `valid_until`
- `offer_data_json`
- `created_at`

A quote belongs to a successful calculation attempt.

## 6. Policies

### `policies`

Issued contracts.

- `id` — PK
- `client_id` — primary client/owner of the CRM record
- `request_id` — FK, nullable
- `quote_id` — FK, nullable
- `provider_id` — FK
- `insured_object_id` — FK, nullable
- `policy_number`
- `policy_type`
- `status` — draft/issued/paid/active/expired/cancelled
- `start_date`
- `end_date`
- `premium`
- `currency`
- `commission`
- `comment`
- `created_at`
- `updated_at`

`request_id` and `quote_id` may be nullable because not every historical or manually entered policy will originate from a tracked calculation.

### `policy_participants`

Participants and roles frozen for the policy.

- `id` — PK
- `policy_id` — FK
- `client_id` — FK
- `role`
- `role_data_json`
- `is_primary`
- `created_at`
- `ended_at`

Policy participant data is intentionally separate from current client data so historical policy context is preserved.

## 7. Renewals

### `renewals`

A renewal process associated with an existing policy.

- `id` — PK
- `policy_id` — FK
- `client_id` — FK
- `target_date`
- `status` — planned/calculation_due/calculating/offer_sent/awaiting_decision/renewed/client_refused/failed
- `calculation_started_at`
- `client_contacted_at`
- `decision_at`
- `completed_at`
- `new_request_id` — FK → `requests.id`, nullable
- `comment`
- `created_at`
- `updated_at`

A renewal may create a new request when active calculation begins.

## 8. Tasks

### `tasks`

Operational reminders/actions.

- `id` — PK
- `client_id` — nullable FK
- `request_id` — nullable FK
- `policy_id` — nullable FK
- `renewal_id` — nullable FK
- `title`
- `description`
- `status` — open/in_progress/completed/cancelled
- `priority` — low/normal/high
- `due_at`
- `completed_at`
- `created_at`
- `updated_at`

At least one meaningful relation or standalone operational context should normally exist, but the schema does not force a single parent type.

## 9. Documents

### `documents`

Metadata for locally stored files.

- `id` — PK
- `client_id` — nullable FK
- `request_id` — nullable FK
- `insured_object_id` — nullable FK
- `policy_id` — nullable FK
- `document_type`
- `original_filename`
- `stored_filename`
- `relative_path`
- `mime_type`
- `file_size`
- `sha256`
- `document_date`
- `created_at`
- `archived_at`

The SHA-256 allows duplicate detection and integrity checks.

The application should validate that a document has at least one valid business association.

## 10. Communications

### `communications`

Customer communication history.

- `id` — PK
- `client_id` — FK
- `request_id` — nullable FK
- `channel` — telegram/max/whatsapp/phone/email/other
- `direction` — inbound/outbound
- `external_id`
- `message_text`
- `created_at`
- `metadata_json`

Large media files should be represented through `documents`, not embedded in communication rows.

## 11. History and events

### `events`

Append-oriented event/audit log.

- `id` — PK
- `entity_type`
- `entity_id`
- `event_type`
- `data_json`
- `created_at`

Examples:

- `client.created`
- `client.updated`
- `request.created`
- `request.status_changed`
- `calculation.started`
- `calculation.failed`
- `quote.received`
- `quote.selected`
- `policy.created`
- `policy.paid`
- `renewal.created`
- `renewal.completed`

This event log is not intended to replace the normalized tables. It preserves important history and provides an integration point for n8n and future AI tooling.

## 12. Historical snapshots

Current client records are not sufficient to reconstruct old insurance applications. Therefore, insurance-specific participant and policy records store their own role/context data.

For mutable identity documents and similar data, the application should maintain historical records rather than overwrite the only copy. The exact implementation may use dedicated history tables for identity/document records once those fields are implemented.

## 13. Main relationships

```text
clients 1 ─── N client_contacts
clients N ─── N clients             (through client_relationships)
clients 1 ─── N requests
requests 1 ─── N request_participants
requests 1 ─── N calculation_attempts
requests 1 ─── N quotes
requests N ─── N insured_objects   (through request_objects)
requests 1 ─── N policies          (historically possible, though normally 0..N)
policies 1 ─── N policy_participants
policies 1 ─── N renewals
renewals 0..1 ─── 1 request
providers 1 ─── N calculation_attempts
providers 1 ─── N quotes
providers 1 ─── N policies
```

## 14. Important business rules

1. A person can be a client without ever having a policy.
2. A request can end without a policy.
3. A request can have many calculation attempts.
4. A calculation attempt can fail without producing a quote.
5. A request can have multiple quotes.
6. Only one quote should normally be selected for a resulting policy, but the database should not destroy other offers.
7. A vehicle owner, policyholder, and driver are independent roles.
8. A request may have multiple participants in the same role, such as several drivers or travellers.
9. Policy participants preserve the historical state relevant to the issued policy.
10. A policy may have a renewal even when the client ultimately refuses to renew.
11. A renewal may create a new request.
12. Client data changes must not erase historical policy context.
13. Documents are files plus metadata, not opaque blobs inside normal business rows.
14. n8n and AI integrations must use application services/API rather than direct SQL access.

## 15. Indexing priorities

Initial indexes should cover:

- `clients` by normalized name and contact values;
- `client_relationships` by both client IDs;
- `requests` by client, status, insurance type, and creation date;
- `request_participants` by request and client;
- `calculation_attempts` by request and provider;
- `quotes` by request and status;
- `policies` by client, policy number, provider, and end date;
- `renewals` by target date and status;
- `tasks` by due date and status;
- `documents` by client/request/policy and SHA-256;
- `communications` by client/request and creation date;
- `events` by entity and creation date.

## 16. Deliberately deferred schema decisions

The following are not frozen yet:

- exact product-specific fields for OSAGO, KASKO, mortgage, travel, accident, property, and DMS;
- dedicated vehicle table versus JSON-backed vehicle data;
- detailed identity-document history tables;
- payment records;
- insurer-specific API/browser session state;
- AI conversation persistence;
- full-text search implementation.

These should be introduced only when the corresponding workflow is implemented.
