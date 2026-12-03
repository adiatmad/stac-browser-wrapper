# Tasks: Planet Disaster Data Catalog Navigation

- [x] Inspect repository instructions, current STAC crawler, metadata extraction, tests and OAM/TMS handoffs.
- [x] Confirm Source Cooperative's root/event catalog structure and licensing notes; record raw-JSON access limitation.
- [x] Create an isolated feature branch from main.
- [x] Add and test Planet root/event URL validation and event-link parsing.
- [x] Add and test parent metadata inheritance and phase normalization.
- [x] Add and test Planet visual asset selection and mask/analytic exclusion.
- [x] Add Planet event picker and enforce global-root selection boundary.
- [x] Add Vantor Open Data event picker with same-origin STAC child/collection link validation and a separate dropdown.
- [x] Apply the same 250-Item cap and source-specific provider/license fallbacks to selected Vantor events.
- [x] Verify OAM remote prefill uses `source_url` for the GeoTIFF and `external_url` for the STAC Item; keep local file handoff separate.
- [x] Apply a 250-Item cap to selected Planet event crawls.
- [x] Restrict the verified Vantor HOT TMS/JOSM endpoint to Vantor scenes.
- [x] Add provider-agnostic public XYZ/TMS URL template input and validation for Tasking Manager/iD Editor and JOSM.
- [x] Document the boundary that STAC/COG URLs are not tile endpoints and require an existing tile service.
- [x] Update README and feature specification.
- [x] Stabilize browser smoke coverage against the live OpenGeo directory and assert the Planet entry point is visible.
- [x] Run the 82-test unit suite, UI dependency compatibility, desktop/mobile browser smoke, and complete diff review.
- [x] Record live Source Cooperative and OAM ingestion verification limitations.
