# Feature Specification: Planet Disaster Data XYZ/TMS Handoff

**Status:** Implemented in PR #45; rendering in an editor not yet verified.

## User outcome

For selected Planet Disaster Data scenes, the mapper can copy one combined HOT XYZ tile URL for Tasking Manager/iD Editor and a TMS-formatted URL for JOSM, consistent with the existing Vantor workflow.

## Evidence

- HOT STAC collection `planet-opendata` exposes Planet scene IDs and a `visual` COG asset.
- A live sample Planet scene was found in HOT STAC with the same item ID as its Source Cooperative STAC record: `20261214_054027_20_300b`.
- HOT TiTiler item TileJSON resolved the sample Planet item's `visual` asset and reported its geographic bounds and zoom range.
- HOT's imagery usage guide documents collection mosaic URLs with comma-separated `ids` and `assets=visual`.
- The Planet sample `visual` asset has four bands and does not declare a nodata value. The Planet URL therefore does not override nodata.
- Planet's dataset description states CC-BY-NC-4.0 and links an OpenStreetMap waiver.

Sources:
- https://api.imagery.hotosm.org/stac/collections/planet-opendata/items?limit=3
- https://api.imagery.hotosm.org/raster/collections/planet-opendata/items/20261214_054027_20_300b/WebMercatorQuad/tilejson.json?assets=visual
- https://docs.imagery.hotosm.org/usage/using-imagery/
- https://data.source.coop/planet/disasterdata/catalog.json

## Scope

- Identify Planet selections from their source STAC item URLs, not provider display names.
- Build collection mosaic URLs against HOT's `planet-opendata` collection using `assets=visual`.
- Preserve Vantor's existing collection, URL structure, and `nodata=0` behavior.
- Show Planet's CC-BY-NC-4.0 license and OpenStreetMap waiver notice next to its handoff.
- Warn when an XYZ/TMS URL reaches 7,000 characters. This is an advisory threshold, not a confirmed HOT server limit.

## Acceptance criteria

1. Planet selections use HOT's `planet-opendata` collection and their selected STAC Item IDs.
2. Planet URLs include `assets=visual` and do not add an unverified `nodata` override.
3. Tasking Manager/iD URLs use `{z}/{x}/{y}`; JOSM URLs use the `tms:` prefix with `{zoom}/{x}/{y}`. Do not invert Y solely because the URL uses the `tms:` prefix; HOT declares the `WebMercatorQuad` tile matrix, and no south-origin requirement has been verified.
4. Planet detection uses `item_url` and does not depend on provider label text.
5. Vantor URLs retain `vantor-opendata`, `assets=visual`, and `nodata=0`.
6. Planet license and waiver guidance is visible near generated URLs.
7. Long URLs produce an advisory warning for both built-in providers and custom URLs.
8. Tests cover Planet/Vantor URL construction, item URL detection, missing IDs, and the warning threshold.

## Non-goals

- No new tile service is created or hosted.
- No global catalog crawl is added.
- No changes are made to OAM's backend or Tilepack API.
- No claim is made that a live tile image was visually validated in Tasking Manager, iD Editor, or JOSM.

## Verification

- HOT TileJSON was queried with the six selected Planet scene IDs and returned a valid mosaic template.
- HOT documents the `WebMercatorQuad` tile matrix endpoint. The JOSM `tms:` prefix alone is not evidence that the server uses a south-origin tile row scheme.
- Automated CI: see the checks on the follow-up fix PR.
- HOT STAC and TileJSON requests: performed for a live Planet sample item.
- Actual tile pixels and editor rendering: not independently verified.
