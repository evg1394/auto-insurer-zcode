# Development Log — 2026-10-05 — Insurance request foundation

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Goal
Start the next high-value domain slice after clients, tasks and vehicles: the insurance request/case that connects a requesting client, insurance product, participants and insured objects.

## Implemented
- Added migration 0011_request_foundation.
- Added requests table for the central insurance case.
- Added request_participants for insurance-specific roles without putting roles on Client or Vehicle.
- Added generic insured_objects table with a reusable link to Vehicle.
- Added request_objects many-to-many links between requests and insured objects.
- Added service/API operations to create, read, update and list requests.
- Added participant add/remove operations.
- Added vehicle-object link add/remove operations.
- Added validation coverage for insurance types, sources, statuses, participant roles, dates and request objects.

## Domain boundary
The request client_id is the primary/requesting CRM client. This does not imply that the same client is the policyholder, owner, insured person or driver.

Participant roles are request-specific. A client can appear multiple times across requests and can have different roles in different requests. Multiple drivers and multiple other participants are supported.

For the first vertical slice, insured-object API operations accept vehicles. The generic insured_objects wrapper keeps the request model ready for future property/travel/other object types without changing the request-to-object relationship.

## Current workflow target

Client → Request → Participants + Vehicle → Calculation Attempts / Quotes → Policy

Calculation attempts and quotes are intentionally deferred to the next slice.
## 2026-10-05 — request foundation green checkpoint

Local verification completed after migration 0011: the database migration applied successfully, pytest reports 75 passed, and Ruff reports All checks passed. The backend foundation is ready for the first request UI slice, starting with OSAGO.
## 2026-10-05 — OSAGO request UI checkpoint

Local verification is green after adding the first OSAGO request UI slice: pytest reports 77 passed and Ruff reports All checks passed. The next verification step is manual browser testing of request creation from a client card.

## 2026-10-05 — Product/UX agreements captured

Manual verification produced several durable request-card UX decisions: default request period is start date + one year − one day with manual override; auto-generated request titles use only surname + first name; vehicle choices show description first and the selection control on the right; vehicle display uses «Make Model, year». Shared/reusable vehicles are now a many-to-many client association and may be discovered through one-hop client relationships without duplication. Client-card vehicle actions should remain equal-sized and visually separated from content, while checkbox rows follow left-to-right reading order. Visual theming/color polish is intentionally deferred until the main CRM domains are functionally assembled; usability/alignment fixes continue during development.


## 2026-10-05 — OSAGO product data slice implemented

- Added migration 0013 with nullable `requests.product_data_json` JSONB storage.
- Added schema normalization/validation for OSAGO product parameters: driver admission mode, usage purpose, usage territory and usage period.
- Added request participant validation for driver license series, number and issue date in `role_data_json`.
- Extended request service/read models and API contracts to persist and return product-specific request data.
- Extended the request dialog with a «Параметры ОСАГО» section and per-driver ВУ fields.
- Tests were expanded for the new request model and validation paths.

Local pytest/Ruff verification of this slice is pending; the code is ready for the next local migration/test checkpoint.


## 2026-10-05 — OSAGO data refinements

- Made driver experience start date mandatory whenever driver-license data is entered.
- Added optional separate experience start dates for categories A, B, C and D.
- Kept license issue date as supporting document data rather than the experience anchor.
- Removed manual OSAGO insurance territory from the data-entry UI and payload; insurer-side territory determination will use the owner's address.
- Changed the OSAGO usage-period choices to 3–9 months plus «10 и более», stored canonically as 12 months.
- Added validation coverage for the revised experience and usage-period rules.

No new database migration is required because these refinements stay inside existing JSONB fields.

## 2026-10-05 — vehicle category drives OSAGO request experience

- Added `vehicles.vehicle_category` with supported categories A/B/C/D via migration 0014.
- Removed the generic overall driver-experience concept from the request participant model.
- Kept category-specific experience start dates A/B/C/D as the driver's historical source data.
- Added service-controlled `application_experience_start_date`, derived from the selected vehicle category and the driver's matching category experience.
- The request UI now shows «Стаж для заявки» as a read-only field and refreshes it when the selected vehicle changes.
- Request creation blocks completion when a selected vehicle has no category or a driver has no experience date for the selected vehicle category.

This gives the future automation layer a stable request-level field to send to insurer/aggregator forms without manually editing driver history.
