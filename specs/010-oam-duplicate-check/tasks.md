# Tasks: OAM uploader-aware duplicate checks

- [x] Inspect app instructions, existing duplicate checker, tests, and UI status rendering.
- [x] Verify the latest HOTOSM/OpenAerialMap uploader lookup route and STAC extension schema on upstream main.
- [x] Add uploader external-ID lookup before STAC search.
- [x] Treat public 404 and lookup failures as inconclusive when no published STAC match exists.
- [x] Match exact `properties.oam:external_id` values.
- [x] Preserve exact Item ID, spatial overlap, pagination limits, and trusted-link checks.
- [x] Add regression tests for uploader success, STAC external-ID matching, and ambiguous 404.
- [ ] Run focused and full unit tests in CI.
- [ ] Verify desktop/mobile browser smoke checks.
- [ ] Verify live production uploader lookup response for a known published item.
- [ ] Review full diff and confirm upload/publication safeguards are unchanged.
