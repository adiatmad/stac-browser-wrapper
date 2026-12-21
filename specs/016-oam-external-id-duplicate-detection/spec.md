# Feature Specification: OAM External-ID Duplicate Detection

**Status:** Core lookup merged; follow-up warning-state correction CI verified.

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
6. A completed search with no published match is marked inconclusive because public lookup cannot distinguish an unused ID from an unpublished upload. The UI must not show the green “Ready for submission” state.
7. Existing pagination, request-host validation, page/item caps, and missing-bbox safeguards remain unchanged.
8. Regression tests cover uploader lookup success, STAC external-ID fallback, and lookup failure.

## Non-goals

- No OAM upload is initiated by this feature.
- No private authentication token or user session is added.
- No claim is made that a public 404 proves the external ID is unused by an in-progress upload.

## Verification

- Core lookup CI passed on merged commit `348842b66ee620f715dbc48370b7ca80de7da611` (run [50749310178](https://github.com/adiatmad/stac-browser-wrapper/actions/runs/50749310178)).
- Follow-up PR #43 unit, dependency-compatibility, desktop/mobile browser-smoke, and PR review jobs passed (runs [50749462567](https://github.com/adiatmad/stac-browser-wrapper/actions/runs/50749462567) and [50749462541](https://github.com/adiatmad/stac-browser-wrapper/actions/runs/50749462541)).
- Live production lookup request: not verified; the endpoint was inaccessible from the available web fetch. Upstream route and response semantics were verified from source.
