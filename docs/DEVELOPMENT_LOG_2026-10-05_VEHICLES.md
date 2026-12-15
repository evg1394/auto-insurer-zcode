# Development Log — 2026-10-05 — Vehicle foundation

> **Историческая запись.** Описывает состояние на дату записи; с 0.2.0 проект работает только на SQLite
> (PostgreSQL удалён), лицензия — MIT. Актуальное состояние — `README.md`, `docs/SESSION_START.md`.

> **Исторический документ.** Оставлен для истории; актуальные инструкции — README, Wiki, docs/SESSION_START.md.

## Goal
Move from the task slice to the next high-value domain for the main OSAGO/KASKO workflow: reusable vehicle records attached to client cards.

## Implemented
- Added dedicated PostgreSQL `vehicles` table in migration `0007_vehicles`.
- Added reusable vehicle fields: make, model, year, registration number, VIN, PTS, STS, comment, timestamps and archive marker.
- Added API/service operations to list, create, edit and archive vehicles.
- Added vehicle validation: VIN normalization/format and a requirement for at least one basic vehicle identifier.
- Added an «Автомобили» section to the client card with add/edit/delete controls.

## Domain boundary
The vehicle record is a reusable CRM object linked to a client for convenience. It does **not** encode the legal insurance role of owner, policyholder or driver. Those roles remain request/policy participant data, so one vehicle can later be used in different insurance cases with different participants.

## Deferred
- Vehicle-specific document files and document history.
- Historical owners/keepers as a formal temporal relationship.
- Linkage to requests/policies and insurance-specific participant roles.
- Automatic lookup/decoding by VIN or registration number.
- More detailed vehicle attributes needed by specific insurers.


## 2026-10-05 — vehicle validation fix

The vehicle validation test exposed an input-normalization ordering issue: Pydantic's field length constraint rejected a VIN with harmless surrounding spaces before the model-level normalization could strip them. The VIN input bound was widened to allow formatting whitespace; the validator still normalizes and requires the final VIN to be exactly 17 valid characters.


## 2026-10-05 — vehicle identifiers refined

Domain clarification: VIN is optional. A vehicle may instead be identified by a body number and/or chassis number. Registration number (ГРЗ) and STS are optional because a new vehicle may not yet be registered. The vehicle passport is modeled as PTS or electronic PTS (ЭПТС), with its number stored separately. Added migration 0008 and corresponding schema/UI/test coverage.


## 2026-10-05 — passport type validation fix

The vehicle validation test exposed the same normalization-order issue as VIN: the lowercase regex constraint rejected uppercase EPTS before the model validator could normalize it. The field now accepts an input token first; the validator trims/lowercases it and then allows only `pts` or `epts` internally.


## 2026-10-05 — vehicle document rules refined

Vehicle documents now support required issue dates, structured PTS/ЭПТС/СТС series and numbers, and a special-document mode for ПСМ / foreign vehicles. Standard validation is strict: PTS series 2 digits + 2 Cyrillic letters with a 6-digit number; ЭПТС 15 digits; STS 4-digit series or rare 2-digit + 2-Cyrillic-letter series with a 6-digit number. VIN remains optional and rejects I/O/Q. The UI adds live masks/restrictions and date fields; special-document mode turns off standard masks for exceptional document formats.


## 2026-10-05 — Russian PTS label normalization fix

A validation test exposed that the API accepted the internal `pts` / `epts` values but rejected the Russian labels `ПТС` / `ЭПТС` before document validation. The validator now normalizes those Russian labels to the internal values, while keeping the stored representation as `pts` / `epts`.


## 2026-10-05 — vehicle load/save regression and catalog

Manual verification exposed a critical compatibility bug: VehicleRead inherited the strict create/update validator, so one legacy vehicle row with a non-canonical PTS series caused every client-card vehicle GET to return HTTP 500. The read schema is now validation-light so persisted legacy rows can be displayed, while a new migration normalizes obvious legacy Latin-lookalike document series and PTS type labels. The vehicle editor also keeps the modal open until the refreshed vehicle list loads successfully.

ГРЗ validation was tightened to allow digits plus only the permitted Russian registration letters А, В, Е, К, М, Н, О, Р, С, Т, У, Х and their Latin look-alikes A, B, E, K, M, H, O, P, C, T, Y, X. Whitespace is removed for canonical storage.

The vehicle editor now also queries the public Cars Base /full endpoint through a local CRM API route. The CRM caches the normalized mark/model catalog in-process for 24 hours and keeps manual text entry available if the external catalog is unavailable.


## 2026-10-05 — Cars Base fetch compatibility

The Cars Base endpoint is documented as public `/full`, but the CRM was treating any response-decoding problem as an unavailable catalog. The client fetch was hardened by explicitly requesting identity content encoding and decoding the response bytes as UTF-8 with BOM tolerance. This keeps the external catalog integration independent from browser CORS and from the response compression behavior of the remote server.

## 2026-10-05 — catalog verification checkpoint

Manual verification confirmed that the CRM vehicle-catalog API is healthy: `GET /api/vehicle-catalog` returns HTTP 200 and a complete JSON catalog containing 426 makes. The browser displays the JSON with Cyrillic text correctly, and the vehicle editor catalog is currently working normally.

The earlier «catalog unavailable» symptom is therefore closed as a verified transient/UI-state issue; no further backend change is required for the catalog at this checkpoint.

## 2026-10-05 — green test checkpoint

After the vehicle/catalog and global-search changes, the local verification suite is green: `pytest -q` reports 40 passed, and `ruff check src tests` reports `All checks passed!`. This is the current validated checkpoint before moving to the next domain slice.


## 2026-10-05 — Reusable vehicle sharing refinement

The vehicle model was normalized so a vehicle is no longer tied to a single client through `vehicles.client_id`. Migration 0012 adds `client_vehicle_links`, migrates existing associations, and removes the single-client column. The client card now supports searching for and linking an existing vehicle, unlinking a vehicle without deleting it, and displaying vehicles inherited through one-hop client relationships. The OSAGO request vehicle selector uses the same client vehicle API, so shared or inherited vehicles become selectable there automatically.
