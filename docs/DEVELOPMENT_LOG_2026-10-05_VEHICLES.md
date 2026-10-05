# Development Log — 2026-10-05 — Vehicle foundation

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
