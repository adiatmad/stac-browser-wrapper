# Feature Specification: OAM External-ID Duplicate Detection

**Status:** Implemented on feature branch; CI verification pending.

## User outcome

Before handing imagery to OAM, the mapper can identify an existing successful upload by the source system's `external_id`, recover the actual OAM STAC Item ID, and avoid submitting the same source identifier again.

## Evidence and upstream contract

- OAM uploader API: `GET /api/v1/uploads/lookup?external_id=...`.
- The public lookup returns a published item only. Its response includes `external_id`, `item_id`, and `status`; the item ID is the OAM upload ID.
- OAM deliberately returns 404 both when no upload exists and when an upload is not yet published. A public caller cannot distinguish those states through this endpoint.
- OAM STAC schema stores the source identifier in `properties.oam:external_id`; it is distinct from the STAC Item `id`.
- Sources:
  - https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/README.md
  - https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/app/uploads/upload_routes.py
  - https://github.com/hotosm/openaerialmap/blob/main/docs/dev/ingest/schema.md
  - https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/pipeline/metadata/metadata.py

## Scope

- Query the public uploader lookup first when a source ID is available.
- Treat a valid successful response as authoritative and use its `item_id` for the OAM link.
- On 404 only, fall back to the OAM STAC items search and compare `properties.oam:external_id` exactly.
- Preserve exact legacy STAC Item-ID matching and spatial-overlap detection.
- Treat lookup errors and malformed successful responses as check failures.
- Clearly disclose that public lookup cannot reveal unpublished uploads.

## Acceptance criteria

1. A successful uploader lookup with the exact external ID reports an existing upload and links using the returned OAM item ID.
2. A malformed lookup response or a non-404 HTTP error does not become a false not-found result.
3. A 404 falls back to the existing bounded STAC search.
4. STAC fallback compares the source ID with `properties.oam:external_id` using exact equality.
5. Legacy exact Item-ID and spatial-overlap checks remain available.
6. A completed search with no published match states that unpublished uploads are not visible to public lookup.
7. Existing pagination, request-host validation, page/item caps, and missing-bbox safeguards remain unchanged.
8. Regression tests cover uploader lookup success, STAC external-ID fallback, and lookup failure.
9. A spatial overlap counts as an existing upload only when the capture day (UTC) matches. Imagery of the same area from another day is reported as a note with a link, not as a duplicate.
10. When either capture date is missing, the overlap still warns and asks for a manual check.
11. A scene without a footprint geometry is compared using its own bounding box.

## Non-goals

- No OAM upload is initiated by this feature.
- No private authentication token or user session is added.
- No claim is made that a public 404 proves the external ID is unused by an in-progress upload.

## Verification

- Automated CI: pending.
- Live production lookup request: not performed; no live upload data or credentials are required for the mocked regression tests.
