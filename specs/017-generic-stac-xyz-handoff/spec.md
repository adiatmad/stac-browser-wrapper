# Feature Specification: Generic STAC XYZ/TMS Handoff

**Status:** Implemented on feature branch; verification pending.

## User outcome

A mapper can use imagery discovered from any supported STAC provider in Tasking Manager/iD Editor or JOSM when a compatible XYZ/TMS tile service already exists. The app keeps the verified HOT Vantor integration and formats a user-supplied tile URL for the target editor.

## Evidence and upstream compatibility

- The OAM Tilepack API operates on OAM's own `openaerialmap` STAC collection and creates MBTiles or PMTiles archives from OAM imagery.
- It does not accept arbitrary external STAC collections or COG URLs, and it does not provide a live XYZ endpoint.
- A STAC Item URL or COG asset URL is not an XYZ/TMS tile template.
- Sources:
  - https://github.com/hotosm/openaerialmap/tree/main/backend/tilepack-api
  - https://github.com/hotosm/openaerialmap/blob/main/backend/tilepack-api/README.md

## Scope

- Preserve automatic verified HOT XYZ/TMS URL generation for Vantor.
- Keep a separate existing tile URL template for PRE, POST, and ALL scene groups.
- Validate HTTPS URL structure and required `{z}` or `{zoom}`, `{x}`, and `{y}` placeholders.
- Format the URL for Tasking Manager/iD Editor and JOSM without changing its host, path, query, or other service parameters.
- State clearly that the external service must already serve the intended imagery; selected STAC Item IDs are not injected into a custom endpoint.
- Explain that the app does not create or host tiles from arbitrary STAC Items or COG assets.

## Acceptance criteria

1. Vantor continues to generate the verified HOT endpoint without requiring a custom URL.
2. Any STAC provider can use an existing compatible public HTTPS XYZ/TMS template.
3. The template must contain exactly one `{x}`, one `{y}`, and exactly one of `{z}` or `{zoom}`.
4. HTTP URLs, credential-bearing URLs, malformed URLs, unsupported placeholders, and templates missing required placeholders are rejected.
5. Tasking Manager/iD output uses `{z}`; JOSM output uses the `tms:` prefix and `{zoom}`.
6. Custom service query parameters are preserved.
7. The UI does not imply that selected STAC Item IDs are automatically added to the external service.
8. The UI states that the app does not host or generate tiles.
9. Regression tests cover valid templates and invalid inputs.

## Non-goals

- No tile server or COG-to-XYZ renderer is deployed by this app.
- No arbitrary external COG is sent to OAM's Tilepack API.
- No OAM backend changes.
- No automatic PRE/POST/ALL mosaic generation.
- No claim that MBTiles or PMTiles are live XYZ endpoints.

## Verification

- Automated tests: pending.
- Live tile rendering in Tasking Manager/iD Editor and JOSM: pending; requires a real provider tile endpoint and target-client smoke tests.
