# Specification: one map link per disaster, an alert, and no more Streamlit

**Created**: 2026-12-25. The owner chose these three parts.

## Why

- OpenAerialMap takes the images of Planet and Vantor by itself (`specs/022-all-of-openaerialmap`), so "help with uploading" is no longer the main job. One link for all images of a disaster, before and after, is what OpenAerialMap doesn't have. People ask for it there since 2018: https://github.com/hotosm/openaerialmap/issues/121
- Nobody hears about a new disaster without opening the page.
- Two versions with the same rules cost double work: the fault of 022 had to be fixed twice. The Streamlit app also falls asleep.

## Requirements

- **FR-001** The first screen MUST say what the page is for: one map link per disaster. The links come before the images.
- **FR-002** A feed MUST have one message per new disaster, with the number of images and a link that opens it. A disaster without images waits.
- **FR-003** If one provider is down, the other MUST still be announced.
- **FR-004** The first run announces what is already there, and says so.
- **FR-005** `app.py` MUST only lead to the page, so old links still work.
- **FR-006** The rules MUST stay tested. `tests/web/answers.json` has the answers that both versions gave on the last day.

## What is lost with Streamlit

- 12 public catalogs that don't let web pages read them.
- The helper that made an image inside one ZIP file of SpaceEye-T readable for OpenAerialMap. It needed a server that was never set up.
- The question to the uploader if an ID was used. The page compares the ID with the published images.

## Get the old code back

The last version with the full app is commit `19ad820`: https://github.com/adiatmad/stac-browser-wrapper/tree/19ad820569493b838db282d1bfc418b9d1628486

## What the link says about missing images

Added on 25 December 2026. HOT takes images from Planet and Vantor every few hours, so right after a disaster some are missing there.

- Planet: the link has only the images that HOT has. Planet's merged mosaics have another ID at HOT, so the page finds them by the link to their source.
- Vantor: the link has all images and is there at once. A test on the live service showed that a missing image doesn't break the link. A note says how many are missing.

## Not included

- Shorter links, and a weekly check for new sources of OpenAerialMap. The owner left them out.
- Alerts for new images of a disaster that was announced already.
- Alerts per country or area.
