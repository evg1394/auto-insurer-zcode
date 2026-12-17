# Auto Insurer CRM — Data Model

## 0. User-facing terminology (0.3.0)

The interface uses one entity — **Task**:

- a policy-issue task (`requests` table, with its participants, objects, snapshots, calculations, quotes and
  policies) has the seven insurance stages;
- a simple task (`tasks` table) has the stages Новая / В работе / Выполнена / Отменена and the types
  renewal, call, greeting, other.

Both kinds are shown in one list on the «Задачи» page; the stage board is a view inside that section.

## 1. Database principles

The database is SQLite (WAL) with a normalized relational core and JSON fields only where
product-specific structure is not yet stable.

Principles:

- Every table has a stable primary key (`id`).
- Timezone-aware timestamps are preferred (stored as ISO-8601 text on SQLite).
- Foreign keys are enabled and enforced.
- Deletion should normally be soft or prevented when historical records depend on the entity.
- Historical business data must remain understandable after client data changes.
- JSON columns are stored as text on SQLite.
- Files are stored outside the database; the database stores metadata and local paths.
- Database-specific features should be used deliberately, not for complexity's sake.

## 2. Core tables

### `clients`

Represents a person or organization.

Fields:

- `id` — PK, UUID
- `client_type` — `person` / `organization`
- `last_name`
- `first_name`
- `middle_name`
- `birth_date`
- `is_nonresident` — person-level residency flag for insurance/document workflow
- `organization_name`
- `tax_id` — optional
- `comment`
- `created_at` — timestamptz
- `updated_at` — timestamptz
- `archived_at` — nullable timestamptz

A client is never deleted merely because they are no longer active.

### `vehicles`

Reusable vehicle records for client cards and future insurance requests.

Fields:

- `id` — PK, UUID
- `make`, `model`, `year`
- `vehicle_category`
- `is_foreign_registered` — whether the vehicle is registered in a foreign state; independent from special document mode
- `registration_number` — optional ГРЗ
- `vin` — optional; standard validation excludes I, O and Q
- `body_number` — optional
- `chassis_number` — optional
- `pts_type` — `pts` / `epts` for standard vehicle passport
- `special_document_mode` — bypasses standard document format masks for ПСМ / foreign vehicles
- `special_document_type` — `psm` / `foreign`
- `pts_series`, `pts_number`, `pts_issue_date`
- `sts_series`, `sts_number`, `sts_issue_date`
- `comment`
- `created_at`
- `updated_at`
- `archived_at`

Standard validation rules are:
- PTS series = 2 digits + 2 Cyrillic letters; number = 6 digits; issue date required when PTS is present.
- ЭПТС = 15-digit number; issue date required when ЭПТС is present.
- STS series = 4 digits or rare 2 digits + 2 Cyrillic letters; number = 6 digits; issue date required when STS is present.
- ГРЗ and STS may be absent for a new/unregistered vehicle.
- VIN may be absent when body/chassis identification is available.

### `client_contacts`

Contact channels for a client.

- `id` — PK, UUID
- `client_id` — FK → `clients.id`
- `contact_type` — phone/email/telegram/max/whatsapp/other
- `value`
- `normalized_value`
- `is_primary`
- `comment`
- `created_at`
- `archived_at`

Indexes should support lookup by `normalized_value`.

### `client_relationships`

Relationships between separate client records.

- `id` — PK, UUID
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

- `id` — PK, UUID
- `client_id` — primary/requesting client
- `insurance_type` — osago/kasko/mortgage/accident/travel/property/dms/etc.
- `status` — draft / awaiting_documents / calculating / quote_sent / underwriting / awaiting_payment /
  issued / refused / cancelled; refused and cancelled live in the archive
- `source` — telegram/max/whatsapp/phone/email/manual/renewal/etc.
- `title`
- `comment`
- `created_at`
- `updated_at`
- `closed_at`

A request may exist without a resulting policy.

### `client_objects`

Non-vehicle insured objects attached to a client card:

- `id` — PK, UUID
- `client_id` — FK to `clients`, cascade delete
- `object_type` — apartment / house / room / other_building / apartments / land / other
- `title`, `area`, `address`, `cadastral_number`, `market_value`
- `created_at`, `updated_at`

Cars stay in `vehicles` with `client_vehicle_links`; client objects cover flats, houses, rooms, land and similar
property. Request-specific product data (KASKO mileage/credit/bank, mortgage rates/term, VZR Latin names,
accident sum) lives in the request's `product_data_json`.

### `insured_objects`

A reusable object/subject that may participate in insurance cases.

- `id` — PK, UUID
- `object_type` — vehicle/property/travel/other
- `name`
- `data_json` — JSON
- `created_at`
- `updated_at`
- `archived_at`

The initial implementation uses JSON for product-specific attributes. Stable fields can later be normalized.

For OSAGO product data, the request stores at least:
- driver admission: limited / unlimited;
- usage purpose;
- vehicle registration country: Russia / other countries;
- trailer flag;
- registration / technical inspection mode;
- usage period according to the registration-country rules;
- request-level insurance phone and email copied from the selected policyholder by default, but editable for the specific request.

The vehicle registration country belongs to the transport/request context. It must never be inferred from clients.is_nonresident.

### `request_objects`

Many-to-many relationship between requests and insured objects.

- `request_id` — FK
- `insured_object_id` — FK
- `role` — optional contextual role
- composite PK (`request_id`, `insured_object_id`)

## 4. Participants and roles

### `request_participants`

Links clients to a request with one or more insurance-specific roles.

- `id` — PK, UUID
- `request_id` — FK
- `client_id` — FK
- `role` — owner/policyholder/driver/insured/beneficiary/borrower/co_borrower/other
- `role_data_json` — JSON, optional role-specific information
- `is_primary`
- `created_at`
- `ended_at`

A client may occur multiple times in different requests and may have different roles.

A future validation layer may restrict which roles are valid for each insurance type.

For the driver role, role_data_json may contain the current driver's licence and an optional previous licence. Both current and previous licences preserve issue date and category-specific experience. Foreign licences have optional series, a number up to 10 characters, and a required country of issuance; Russian licences keep the standard 4-digit series / 6-digit number validation. A previous licence also stores the previous full name or an explicit "name unchanged" marker.

## 5. Providers and calculations

### `providers`

Insurance companies and aggregators.

- `id` — PK, UUID
- `provider_type` — `insurer` / `aggregator`
- `name`
- `website`
- `enabled`
- `settings_json` — JSON
- `created_at`
- `updated_at`

Provider credentials must not be stored as ordinary provider JSON. Secrets belong in the application secret/configuration layer.

### `calculation_attempts`

Every attempt to calculate through a provider.

- `id` — PK, UUID
- `request_id` — FK
- `provider_id` — FK
- `status` — pending/success/rejected/error/cancelled
- `started_at`
- `finished_at`
- `error_code`
- `error_message`
- `raw_result_json` — JSON

This preserves failed attempts instead of losing operational history.

### `quotes`

Successful offers.

- `id` — PK, UUID
- `request_id` — FK
- `calculation_attempt_id` — FK
- `provider_id` — FK
- `status` — available/selected/rejected/expired
- `premium` — numeric
- `currency`
- `valid_until`
- `offer_data_json` — JSON
- `created_at`

A quote belongs to a successful calculation attempt.

## 6. Policies

### `policies`

Issued contracts.

- `id` — PK, UUID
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
- `premium` — numeric
- `currency`
- `commission` — numeric, nullable
- `comment`
- `created_at`
- `updated_at`

`request_id` and `quote_id` may be nullable because not every historical or manually entered policy will originate from a tracked calculation.

### `policy_participants`

Participants and roles frozen for the policy.

- `id` — PK, UUID
- `policy_id` — FK
- `client_id` — FK
- `role`
- `role_data_json` — JSON
- `is_primary`
- `created_at`
- `ended_at`

Policy participant data is intentionally separate from current client data so historical policy context is preserved.

## 7. Renewals

### `renewals`

A renewal process associated with an existing policy.

- `id` — PK, UUID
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

- `id` — PK, UUID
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

- `id` — PK, UUID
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

- `id` — PK, UUID
- `client_id` — FK
- `request_id` — nullable FK
- `channel` — telegram/max/whatsapp/phone/email/other
- `direction` — inbound/outbound
- `external_id`
- `message_text`
- `created_at`
- `metadata_json` — JSON

Large media files should be represented through `documents`, not embedded in communication rows.

## 11. History and events

### `events`

Append-oriented event/audit log.

- `id` — PK, UUID
- `entity_type`
- `entity_id` — UUID
- `event_type`
- `data_json` — JSON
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

For mutable identity documents and similar data, the application should maintain historical records rather than overwrite the only copy. The exact implementation may use dedicated history tables for identity-document records once those fields are implemented.

## 13. Main relationships

```text
clients 1 ─── N client_contacts
clients N ─── N clients             (through client_relationships)
clients N ─── N vehicles            (through client_vehicle_links)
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
14. n8n and AI integrations must use application services/API rather than direct SQL access for core business operations.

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

## 16. Database-specific opportunities

The schema should remain portable enough for normal relational work.

Candidates include:

- JSON columns for evolving product/provider payloads;
- full-text search for notes/communications where useful;
- vector search later for embeddings and semantic search (not included now);
- database transactions for multi-step CRM state changes;
- constraints and indexes for business invariants.

## 17. Deliberately deferred schema decisions

The following are not frozen yet:

- exact product-specific fields for OSAGO, KASKO, mortgage, travel, accident, property, and DMS;
- dedicated vehicle table versus JSON-backed vehicle data;
- detailed identity-document history tables;
- payment records;
- insurer-specific API/browser session state;
- AI conversation persistence;
- full-text search implementation;
- embeddings/vector tables.

These should be introduced only when the corresponding workflow is implemented.


## 2.1 Current vehicle implementation decision

For the first operational slice, vehicles are represented by a dedicated `vehicles` table rather than being kept only in `insured_objects.data_json`. This is justified by the frequency and stability of vehicle attributes in OSAGO/KASKO workflows. A vehicle may have VIN, body number and/or chassis number; VIN is not assumed to exist. VIN validation excludes I, O and Q. Registration number and STS are optional because a new vehicle may not yet be registered. Standard vehicle documents support PTS and electronic PTS (ЭПТС), with issue dates required whenever a standard document is present. PTS uses series + six-digit number; ЭПТС uses a 15-digit number. STS uses series + six-digit number, with the rare two-digit + two-Cyrillic-letter series accepted. PSM and foreign-vehicle documents are supported through a special-document flag that disables standard format masks while keeping document dates available. A vehicle is currently linked to a client as a reusable CRM vehicle association; legal roles such as owner, policyholder and driver will be assigned later at the request/policy participant level.
## 2.2 Current request foundation implementation

The first request slice is now implemented with four tables:

- requests — the central insurance case, linked to a primary/requesting client and carrying insurance type, workflow status, source, desired dates and comments;
- request_participants — links clients to a request with insurance-specific roles such as owner, policyholder, driver, insured, beneficiary, borrower and co-borrower;
- insured_objects — a reusable object wrapper; the first implementation supports vehicles through vehicle_id while keeping the model extensible for future property/travel objects;
- request_objects — many-to-many links from requests to insured objects, with an optional contextual role.

The request's client_id identifies the CRM's primary/requesting client. It does not assign an insurance role. Legal/product roles remain on request_participants.

The first object API slice accepts vehicle references and reuses one insured_objects row per vehicle. Removing a request-object link does not remove the underlying reusable vehicle or insured object.


## 2.3 Current reusable vehicle association implementation

Vehicles are standalone reusable records. Client association is stored in `client_vehicle_links` rather than `vehicles.client_id`, so one vehicle may be linked to multiple client cards without creating duplicate vehicle records. Existing vehicle-to-client associations are migrated into this table.

The client vehicle API returns direct associations first and then vehicles inherited from one-hop client relationships. Inherited visibility is derived from the existing `client_relationships` graph; it does not create duplicate vehicle links. A user can explicitly link an inherited or otherwise existing vehicle to the current client card when desired.

## 2.4 Current OSAGO request product data implementation

The `requests` table now has a nullable `product_data_json` JSON field for product-specific request parameters. For OSAGO, the current normalized payload stores driver admission mode (`limited` / `unlimited`), usage purpose, and usage period in months. Insurance territory is deliberately not entered manually and is expected to be determined by the insurer from the owner's address. These fields belong to the request because they may differ between insurance cases for the same client and vehicle.

Driver-specific data remains on `request_participants.role_data_json`. For participants with role `driver`, the first OSAGO slice validates and stores driver's license series, number, and issue date. The data is therefore tied to the driver-in-this-request rather than becoming a permanent property of the client card.

This JSON boundary is intentionally provisional: fields that prove stable and broadly reused across calculations can later be promoted into dedicated columns or product-specific tables without changing the core request/participant/object relationships.

`requests.product_data_json` and `request_participants.role_data_json` are the intended application-service inputs for future calculation attempts; insurer integrations should not read or write the database directly.

## 2.5 OSAGO data refinements

For driver participants, `request_participants.role_data_json` stores the driver's license series/number and category-specific experience start dates. `license_issue_date` remains available as supporting document data. At least one category date is required when driver-license data is entered. `category_experience_start_dates` supports A, B, C and D so later calculations can use the correct category-specific driving experience without overwriting the driver's history.

OSAGO product data no longer accepts a manually entered insurance territory. The insurer is expected to determine territory from the owner's address. The request stores only product parameters that the CRM user actually needs to provide.

OSAGO usage period is represented canonically by months: 3 through 9, or 12 for the UI choice «10 и более». The value 12 therefore represents a full-year period for calculation purposes.

## 2.6 Vehicle category drives request experience selection

Vehicles now carry a reusable `vehicle_category` value limited to A, B, C or D. The category belongs to the vehicle because it determines which driver's category experience is relevant for an OSAGO request for that vehicle.

For each driver participant, the CRM stores category-specific experience dates as historical source data. The request service derives `application_experience_start_date` from the selected vehicle category and the driver's matching category date. The UI exposes this derived value as «Стаж для заявки» in a read-only field; it is not manually editable.

This derived request-level value is intentionally stored in the request participant snapshot so future insurer/aggregator automation can use the exact date selected for that request without reinterpreting the driver's historical category data.
