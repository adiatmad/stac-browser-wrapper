# Satellite images of a disaster in one map link

**Choose a disaster and copy one link that shows its satellite images, from before or after, in Tasking Manager, iD or JOSM.**

**[Open the page](https://adiatmad.github.io/stac-browser-wrapper/)** in your browser. There is nothing to install and no account.

## Why I made this

After a disaster, Planet and Vantor share satellite images for free. One disaster can have more than 100 of them. To map with them, you would add them to your map one by one, and check for each if it is from before or after.

This page does that for you:

1. **Choose a disaster.** Planet and Vantor are in one list, newest first.
2. **Choose before or after**, or a part of the map.
3. **Copy one link** for Tasking Manager, iD or JOSM.

The images come from [OpenAerialMap](https://imagery.hotosm.org/), which takes them from Planet and Vantor by itself. The page also shows which images are not there yet, and opens the upload form for those with the details filled in. It never uploads anything by itself.

**What it can't do:** Planet and Vantor each have their own link, also when both have the same disaster. The links are long, because they name each image. Planet's background tiles from before a disaster are not on OpenAerialMap, so they are not in the link. OpenAerialMap can need some hours to add new images. Until then, the page says that images are missing.

## Get an alert for new disasters

Add this link to a feed reader:

    https://adiatmad.github.io/stac-browser-wrapper/feed/disasters.xml

In Slack, type `/feed subscribe` and then the link. Your Slack needs the RSS app for that.

You get one message when Planet or Vantor share the first images of a disaster, not for each new image. GitHub looks for them every half hour, but often skips a turn, so an alert can come some hours late.

## On a bad connection

The page is small and has no server of its own, so it can't fall asleep. Your browser gets the images directly from Planet and Vantor.

- If one of them doesn't answer, you still see the other.
- If your connection drops, you see the list that your device saved last, with its date.
- You can switch the pictures off. One can be 0.4 MB.
- The address contains the disaster, so you can send it to your team.

If Planet's or Vantor's own server is down, this page can't help.

## What else it can do

- **Other catalogs:** search a list of about 130 public catalogs, or paste a link. If a catalog has a search, you can choose an area, days and collections. On 24 December 2026, 107 of 131 opened. 12 don't let web pages read them, and 12 were gone or didn't answer.
- **Public S3 folder:** see the image files in a public folder at Amazon and open the upload form for one.
- **File on your computer:** check your own drone or satellite image with QGIS before you upload it. The file and the report stay on your computer.
- **Your own map service:** turn its link into one for Tasking Manager, iD and JOSM.

## Who it is for

Mappers, Tasking Manager project managers and disaster response teams.

## Built by a non-programmer

I am not a skilled programmer. I knew the problem from my work, and I built this with AI help, mostly the free version of ChatGPT. If you have a small problem that slows you down, start with the tools you already have.

Found a problem or have an idea? [Open an issue](https://github.com/adiatmad/stac-browser-wrapper/issues).

---

# Technical details

The page is `index.html`, `sw.js` and the folder `web/`: plain HTML, CSS and JavaScript without a build step. The rules are in `web/find.js`, `catalogs.js`, `folder.js` and `raster.js`. The screens are `app.js` and `tools.js`.

**The alert** is made by `feed/build.mjs`. GitHub runs it with `.github/workflows/feed.yml`. `feed/seen.json` has the disasters that were announced already.

**The old Streamlit version** was retired in December 2026. `app.py` only shows where the tool lives now, so old links still work. [Specification 023](specs/023-one-link-per-disaster/spec.md) says why, and how to get the old code back.

## Tests

    node --test tests/web/*.test.mjs

One more test opens the page in a real browser. It needs `pip install playwright` and `playwright install chromium`:

    python tests/web_browser_smoke.py

## Images and their license

Planet and Vantor share their disaster images with the license **CC BY-NC 4.0**: name the owner, no commercial use. Planet's [waiver](https://source.coop/planet/disasterdata#openstreetmap-waiver) allows tracing for OpenStreetMap. For Vantor, check their terms first.

For Planet, the page only uses the file that is made for looking at, never the scientific bands or the masks.

## OpenAerialMap

The upload form gets its details through the address, as described in [OpenAerialMap's guide for other systems](https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/README.md#integrating-an-external-system). The check "Already on OpenAerialMap" searches uploads and the images it takes from Planet, Vantor, Maxar and NOAA. It compares the ID, the link to the source, the area and the day. If OpenAerialMap adds another source, it must be added in `web/find.js`.

The list of public catalogs is from [OpenGeo](https://github.com/opengeos/geospatial-data-catalogs).

## License

See LICENSE.

## AI-Assisted Development

This project was developed and/or maintained with AI assistance. AI was used to support parts of the design, implementation, documentation, and/or maintenance workflow. The human maintainer remains responsible for reviewing, validating, and approving the project's code and outputs.
