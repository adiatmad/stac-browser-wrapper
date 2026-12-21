# Feature Specification: OAM uploader-aware duplicate checks

**Status:** Implemented; awaiting CI verification and live API validation.
**Branch:** `fix/oam-external-id-lookup`

## Problem

The OAM v2 STAC Item ID is the uploader-generated upload UUID. It is not the source system's `external_id`. The previous duplicate checker compared the source identifier only with the STAC Item ID, so a successful upload could be reported as missing.

## User outcome

Before preparing an OAM handoff, a mapper can identify an existing successful upload by its original external ID. The app must not label an ambiguous result as ready for submission.

## Upstream evidence

Checked against HOTOSM/OpenAerialMap `main` at commit `d890b2812617f3b234aab116860b8e6824bbd623`:

- `backend/uploader-api/README.md`: documents `GET /api/v1/uploads/lookup?external_id=…` and states that the upload ID is the STAC Item ID.
- `backend/uploader-api/app/uploads/upload_routes.py`: registers `GET /uploads/lookup`; returns public upload state for succeeded uploads.
- `backend/uploader-api/app/uploads/service.py`: public lookup hides non-succeeded uploads from non-owners by returning 404.
- `backend/stactools-hotosm/src/stactools/hotosm/schemas/oam/v0.4.0/schema.json`: defines `oam:external_id` as the source-system identifier on STAC Items.

## Scope and constraints

- Keep the existing inline hosted-app architecture and single-file app contract.
- Query the official uploader lookup endpoint before STAC spatial search.
- Treat uploader lookup 404 as ambiguous: it means no public item was found, but a non-owner cannot distinguish an unknown ID from a hidden in-progress upload.
- Compare STAC `properties.oam:external_id` by exact equality; retain exact Item ID and spatial-overlap fallbacks.
- Do not change OAM publication, upload, or local imagery processing behavior.
- Never show an ambiguous 404 as ready for submission.

## Acceptance criteria

1. A successful uploader lookup for the exact external ID reports an existing upload and links to its OAM Item ID.
2. The uploader lookup uses HTTPS GET with redirects disabled.
3. A lookup failure cannot produce a ready-for-submission result.
4. STAC `properties.oam:external_id` is compared by exact equality.
5. Exact STAC Item ID and spatial-overlap fallbacks remain functional.
6. A public lookup 404 with no STAC match is reported as inconclusive, not ready for submission.
7. Existing pagination bounds and trusted-next-link validation remain unchanged.
8. Regression tests cover successful uploader lookup, exact STAC external ID, ambiguous 404, pagination, unsafe links, and missing bbox.
9. Local-first raster and explicit OAM publication safeguards remain unchanged.

## Verification

- Unit and browser tests: pending CI for this branch.
- Live uploader API response: not yet queried from production; upstream route and response contract were verified from source.
