# Feature Specification: Planet Disaster Data XYZ/TMS Handoff

**Status:** Corrective validation prepared in a follow-up PR; live editor rendering remains unverified.

## User outcome

For selected Planet Disaster Data scenes, the mapper can copy one combined HOT XYZ tile URL for Tasking Manager/iD Editor and a TMS-formatted URL for JOSM, consistent with the existing Vantor workflow.

## Evidence

- HOT STAC collection `planet-opendata` contains some, but not all, Source Cooperative Planet Disaster Data items.
- A live sample Planet scene, `20261214_054027_20_300b`, exists in HOT STAC and its item TileJSON resolves the `visual` asset.
- The six IDs reported by the user were queried through HOT STAC `/search` and each was absent. A collection TileJSON response alone does not prove that its requested IDs exist.
- HOT's imagery usage guide documents collection mosaic URLs with comma-separated `ids` and `assets=visual`, using the `tiles.imagery.hotosm.org` tile hostname.
- HOT's deployed TiTiler-PgSTAC OpenAPI exposes STAC search, collection and item routes; it does not advertise an external-COG tiling route.
- The Planet sample `visual` asset has four bands and does not declare a nodata value. The Planet URL therefore does not override nodata.
- Planet's dataset description states CC-BY-NC-4.0 and links an OpenStreetMap waiver.

Sources:
- https://api.imagery.hotosm.org/stac/collections/planet-opendata/items?limit=3
- https://api.imagery.hotosm.org/raster/collections/planet-opendata/items/20261214_054027_20_300b/WebMercatorQuad/tilejson.json?assets=visual
- https://docs.imagery.hotosm.org/usage/using-imagery/
- https://data.source.coop/planet/disasterdata/catalog.json

## Scope

- Identify Planet selections from their source STAC item URLs, not provider display names.
- Query HOT STAC search before building a Planet mosaic; build URLs only when every selected ID is indexed in `planet-opendata`.
- Use the documented `tiles.imagery.hotosm.org` hostname for Planet tile templates; preserve Vantor's existing API hostname.
- If one or more selected IDs are absent, show the missing IDs and do not generate a misleading URL.
- Preserve Vantor's existing collection, URL structure, and `nodata=0` behavior.
- Show Planet's CC-BY-NC-4.0 license and OpenStreetMap waiver notice next to its handoff.
- Warn when an XYZ/TMS URL reaches 7,000 characters. This is an advisory threshold, not a confirmed HOT server limit.

## Acceptance criteria

1. Planet selections are checked against HOT STAC `/search`; a built-in mosaic URL is shown only when every selected ID is present in `planet-opendata`.
2. Missing Planet IDs are reported explicitly and no built-in URL is generated for an incomplete selection.
3. Planet tile templates use HOT's documented `tiles.imagery.hotosm.org` hostname; Vantor retains its existing `api.imagery.hotosm.org` hostname.
4. Planet URLs include `assets=visual` and do not add an unverified `nodata` override.
5. Tasking Manager/iD URLs use `{z}/{x}/{y}`; JOSM URLs use the `tms:` prefix and `{zoom}/{x}/{y}`.
6. Planet detection uses `item_url` and does not depend on provider label text.
7. Vantor URLs retain `vantor-opendata`, `assets=visual`, and `nodata=0`.
8. Planet license and waiver guidance is visible near generated URLs.
9. Long URLs produce an advisory warning for both built-in providers and custom URLs.
10. Tests cover Planet/Vantor URL construction, HOT STAC ID lookup and batching, item URL detection, missing IDs, and the warning threshold.

## Non-goals

- No new tile service is created or hosted.
- No attempt is made to tile Source Cooperative COGs directly; HOT's deployed API does not document an external-COG endpoint.
- No global catalog crawl is added.
- No changes are made to OAM's backend or Tilepack API.
- No claim is made that a live tile image was visually validated in Tasking Manager, iD Editor, or JOSM.

## Verification

- Automated CI: see the checks on the follow-up fix PR.
- HOT STAC search: performed for the six user-reported IDs (zero matches) and one known indexed sample (one match).
- HOT TileJSON: a known indexed sample resolves its `visual` asset; the collection TileJSON endpoint alone does not validate the selected IDs.
- Actual tile pixels and editor rendering: not independently verified.
