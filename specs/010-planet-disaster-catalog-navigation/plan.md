# Plan: Planet Disaster Data Catalog Navigation

1. Add a source-specific root preset and event selector using the root's advertised same-origin `rel=child` catalog links.
2. Prevent global-root crawling and apply a 250-Item cap to a selected Planet event.
3. Carry source metadata context through the existing recursive static STAC crawler; derive PRE/POST only from explicit metadata or parent catalog labels.
4. Prefer visual GeoTIFF assets for Planet and exclude masks/analytic fallbacks; retain generic non-Planet behavior.
5. Keep the verified Vantor HOT endpoint provider-gated, and add a validated custom public XYZ/TMS template path for any provider.
6. Add focused tests for event-link validation, metadata inheritance, crawl propagation, asset selection, and provider-agnostic tile-template validation/format conversion.
7. Document that arbitrary STAC/COG sources require an existing tile service; do not invent a HOT collection or host a tile server.
8. Run full unit tests and repository CI; inspect the complete diff and report external checks separately.

## Bounded execution contract

- Branch: `feat/planet-disaster-catalog-navigation`, based on the inspected `main` commit.
- No dependencies, imagery downloads, OAM submissions, deployment, merge or release.
- Planet static event crawl: maximum 250 Items.
- Existing STAC API search limits remain 1,000 Items / 10 pages.
- Human approval remains required for merge and publication.
