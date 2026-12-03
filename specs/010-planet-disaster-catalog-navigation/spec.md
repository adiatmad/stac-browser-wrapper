# Feature Specification: Planet Disaster Data Catalog Navigation

**Status:** Implemented on branch; automated CI passed
**Branch:** `feat/planet-disaster-catalog-navigation`

## Problem

The workbench can crawl static STAC catalogs, but pointing it at Planet's global Disaster Data root would recursively traverse multiple unrelated events. It also loses metadata carried by parent catalog/collection documents, can select a non-display raster as a generic TIFF fallback, and currently generates a Vantor-only HOT tile URL for any discovered provider.

## User outcome

A mapper can browse Planet's live event catalog, choose one event, inspect its scene imagery within a clear safety cap, distinguish pre/post-event scenes where the hierarchy advertises that context, and prepare an accurate OAM handoff without downloading imagery or generating an unsupported HOT tile URL.

## Evidence and decisions

- Planet root: https://data.source.coop/planet/disasterdata/catalog.json
- Bhutan event: https://data.source.coop/planet/disasterdata/bhutan-shintaphu-glof-2026-10-29/catalog.json
- Source Cooperative documents the global root as a Portolan/STAC catalog whose child links represent self-contained event catalogs; new events are added as child catalogs.
- This is static STAC, not an Item Search API. Event navigation follows advertised `rel=child` links, not guessed slugs or a global recursive crawl.
- Planet imagery is CC-BY-NC-4.0, attributed to Planet Labs PBC. The OSM waiver only applies to derived data/vector contributions for OSM; it does not make source imagery commercially reusable.
- Event/collection layouts and sensors vary. The app follows advertised STAC links rather than requiring a fixed pre/post/sensor hierarchy.
- Planet assets may include display-ready `visual`, analytic/pansharpened imagery and quality masks. Only a visual display TIFF/COG is eligible for automatic Planet OAM/preview source selection; masks and analytic assets are not silent fallbacks.
- The existing HOT raster tile URL is tied to the Vantor collection. It is only emitted for Vantor items.

## Acceptance criteria

1. The app offers a Planet Disaster Data root preset without fetching it during ordinary startup.
2. Selecting the preset or pasting the Planet root loads it and presents event choices from same-origin HTTPS `rel=child` links only.
3. The global Planet root is never recursively crawled; the user must select one event.
4. Crawling a selected Planet event is capped at 250 discovered Items and reports when the cap is reached.
5. Static STAC metadata (license, providers, sensor hints and phase) is inherited from parent catalog/collection documents when absent from an Item.
6. Parent labels such as `pre-event`, `post-event`, or `baseline` are normalized to PRE/POST; unrecognized phases remain unknown.
7. Planet provider and CC-BY-NC-4.0 license are used as source-specific fallbacks only for Planet Disaster Data URLs when item/parent metadata omits them.
8. Planet display selection prefers an explicitly visual TIFF/COG and never substitutes analytic or mask assets when no visual asset exists.
9. The Vantor HOT TMS/JOSM URL is emitted only when every selected item is identified as Vantor; other providers receive an explanatory message instead.
10. Existing generic STAC discovery, API search caps, non-Planet TIFF fallback, OAM duplicate checking, and user-controlled OAM submission remain intact.
11. Focused regression tests and the existing full GitHub Actions suite pass. Live Source Cooperative fetch and actual OAM server-side ingestion remain separate external checks.

## Non-goals

- Downloading or copying Planet imagery into the GitHub repository.
- Building a tile server, generating XYZ/TMS URLs from COGs, or adding a Planet-specific backend.
- Automatically submitting imagery to OAM.
- Supporting every Planet product type as an OAM-ready source; analytic and mask assets remain available through their STAC metadata but are not silently passed as display imagery.
- Crawling the entire global Planet catalog in one operation.
- Adding runtime dependencies or replacing the existing Streamlit/STAC architecture.

## Verification boundaries

The Source Cooperative root and Bhutan event documentation are publicly indexed and describe the catalog structure and assets. Raw STAC JSON retrieval from this execution environment remains unverified. The 82-test unit suite, UI dependency compatibility check, and desktop/mobile browser smoke test pass. Fixture tests verify catalog navigation and metadata behavior; a live event fetch and OAM ingest remain separate external checks.
