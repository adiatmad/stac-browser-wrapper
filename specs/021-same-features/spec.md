# Specification: the page can do what the Streamlit app can do

**Created**: 2026-12-24
**Why**: The owner asked for it. Two versions with different features are confusing.

## What we measured first

In a real browser on `https://adiatmad.github.io`, from Indonesia, on 2026-12-24:

| | |
|---|---|
| Public catalogs in the list of OpenGeo | 131 |
| Open from the page | 107 |
| Online, but don't let web pages read them | 12 |
| Offline, gone or no answer | 12 |
| The public folder of SpaceEye-T | Opens |

Packing the Streamlit app into the page (stlite) was rejected again: about 40 MB on the first visit, and the same 12 catalogs would stay closed.

## Where each feature is

| Streamlit app | Page |
|---|---|
| Disaster events | Disasters |
| Open a catalog link, list of public catalogs, search with filters | Other catalogs. The search form opens by itself when the catalog has a search |
| Browse a public S3 folder | Public S3 folder |
| Prepare a local file | File on your computer. What people paste stays in their browser |
| Draw a box on the map | "Only images in this part of the map" |
| Tabs All, Before, After for map links | The links follow the choice Before or After |
| Own tile link, list of image IDs, images that HOT doesn't have | Under "See these images behind your map" |
| Raw links, failed requests | "Source pages" and "Which parts?" |

## What is different on purpose

- The page loads 250 images at a time, with a button for more. The app loads a whole catalog without a limit, which can take very long.
- The page can't ask the uploader of OpenAerialMap for an ID (it doesn't allow web pages). It compares the ID with the images that are already published.
- The page has no proxy for ZIP files, because it has no server. The app only has one when `OAM_ARCHIVE_PROXY_BASE_URL` is set.
- 12 catalogs open only in the app. The page says so when one fails.

## Rules

- `web/find.js`, `catalogs.js`, `folder.js` and `raster.js` have rules without a screen, so tests can run them. `app.js` and `tools.js` are the screens. `ui.js` has the small parts that both use.
- `tools.js` loads only when someone opens one of the three other screens. The disaster page stays small.
- `tests/test_web_matches_app.py` compares the rules with `app.py`, also on 2,880 made-up GDAL reports.

## Fixed in the app too

- Images from any public folder got the provider and license of SpaceEye-T. Now only SpaceEye-T's own folder does.
- An `s3://` address counted as a usable image file, but OpenAerialMap can't fetch it.
- A direct link lost everything after `?`.

## Not checked

- The command in a real OSGeo4W Shell on Windows. It is the same text as in the app.
- A real upload.
