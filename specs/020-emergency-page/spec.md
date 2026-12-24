# Specification: a page that works on a bad connection

**Created**: 2026-12-24
**Status**: Live since 2026-12-24.
**Reopens**: the frontend work that was paused on 2026-11-19 (`docs/frontend-migration-plan.md`). The owner asked for it on 2026-12-24.

## Why

People need this tool in the hours after a disaster. The Streamlit app sleeps after 12 hours without visitors, then needs a click and a minute or two. It also loads the images of an event one after the other on one server.

## What we found first

- The two image providers, the search of OpenAerialMap and HOT's image search allow access from `https://adiatmad.github.io`. Measured in a real browser on 2026-12-24, see `docs/m0-browser-feasibility.md`.
- Two addresses don't: the ID lookup of the OpenAerialMap uploader, and Planet's web page with its list of folders. Neither is needed. The search result has the same ID, and on that day the open catalog had all 15 events of the web page.
- Packing the Streamlit app into the browser (stlite) needs about 40 MB on the first visit. That is wrong for a weak connection.

## Requirements

- **FR-001** The page MUST work without a server of ours.
- **FR-002** It MUST do the emergency steps: choose a disaster, see the images, check OpenAerialMap, open the upload form, copy links for mapping tools.
- **FR-003** It MUST give the same answers as `app.py`: labels, order, image file, license, before or after, form link, map links, duplicates.
- **FR-004** If one provider hangs or fails, the page MUST show the other one at once and say what is missing.
- **FR-005** If the connection fails, it MUST show the last saved list with its date. It MUST NOT show an old list when a new one is available.
- **FR-006** Pictures MUST be optional, because one can be 0.4 MB. On a slow connection they start switched off.
- **FR-007** The address MUST contain the disaster, so that a team can share it.
- **FR-008** It MUST NOT upload anything, and MUST NOT run code or HTML that comes from a catalog.

## Not in this page

**Changed on 2026-12-24 by `specs/021-same-features/spec.md`: these parts are in the page now.**

Search in other catalogs, public S3 folders, the preparation of local files, and own tile links. They stay in the Streamlit app. They are not needed in the first hours, and moving them would mean building them twice.

## Limits

- If Planet's or Vantor's own server is down, no page can open new images from it.
- Only disasters that Planet or Vantor release are here.
- The saved copy has the list, not the pictures.
- `web/find.js` and `app.py` have the same rules twice. `tests/test_web_matches_app.py` fails when they differ.

## Plan

Plain HTML, CSS and JavaScript without a build step, so the owner can change it on github.com. `index.html` and `sw.js` in the root, the rest in `web/`. Leaflet 1.9.4 is a copy in this repository and loads only when someone opens the map. GitHub Pages serves the main branch.

## Tasks

- [x] Test access from the real address
- [x] Rules in `web/find.js`, compared with `app.py` on real records
- [x] Page, map, saved copy
- [x] Test with one provider down, one hanging, broken parts, OpenAerialMap down, no internet, slow answers
- [x] Keyboard focus, contrast, phone width, dark mode
- [x] README
- [ ] Turn on GitHub Pages (after the merge)
- [ ] Use it during the next real disaster and write down what was missing
