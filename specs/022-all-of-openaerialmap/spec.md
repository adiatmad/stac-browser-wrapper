# Specification: check everything that OpenAerialMap shows

**Created**: 2026-12-25
**Why**: "Not found on OpenAerialMap" was wrong for most images. The check only searched the collection with uploads (`openaerialmap`). OpenAerialMap also shows images that it takes from Maxar, NOAA, Planet and Vantor by itself. Planet was added on 2026-12-04.

## What we measured first

All 858 usable images of all 27 disasters, on 2026-12-25, with the check of that day:

| Answer | Images | Really there, with the same ID |
|---|---|---|
| Not found | 698 | 485 |
| Not found for this day | 18 | 18 |
| Already on OpenAerialMap | 142 | 142 |

The 213 that are really missing are Planet's basemap tiles from before a disaster. OpenAerialMap skips them on purpose.

The upload form doesn't stop a second copy: it only compares the ID with other uploads.

## Requirements

- **FR-001** The check MUST search all image collections of OpenAerialMap with one question: `/stac/search?collections=...&bbox=...`.
- **FR-002** An exact match (the ID, or the link `derived_from` to the source) MUST win from a match by area.
- **FR-003** The link MUST open the image in its own collection.
- **FR-004** The page MUST say when OpenAerialMap takes the image by itself, and then the upload form is not the main button.
- **FR-005** The page and `app.py` MUST give the same answer.

## Not included

- Basemap tiles that are part of a merged mosaic on OpenAerialMap are still "Not found". That is 40 images of the Venezuela earthquake.
- A new collection of OpenAerialMap must be added by hand, in `web/find.js` and `app.py`.
