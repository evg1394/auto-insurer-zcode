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
