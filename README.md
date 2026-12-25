# STAC Browser Wrapper (STAC-to-OAM Tool)

**Find satellite images after a disaster and get them ready for [OpenAerialMap](https://openaerialmap.org/), without copying details by hand.**

**[Open the page](https://adiatmad.github.io/stac-browser-wrapper/)** in your browser. There is nothing to install and no account.

## Why I made this

After a disaster, some satellite companies share images for free. But the images sit in technical catalogs. To share one on OpenAerialMap, you open its page, find the right file, and copy the date, sensor, provider and license by hand. Then you do it again for the next image.

This tool brings those steps together:

1. **Choose a disaster.** Planet and Vantor events are in one list, newest first.
2. **See what is there**: the images, their dates and where they are.
3. **Check** whether an image is already on OpenAerialMap. It takes most Planet and Vantor images by itself, so often you don't need to upload.
4. **Open the OpenAerialMap upload form** with the details already filled in. You review them and submit.

You can also copy a link that shows the images behind your map in Tasking Manager, iD or JOSM.

You always make the final decision. The tool never uploads or publishes anything by itself.

## On a bad connection

The page is small and has no server of its own, so it can't fall asleep. Your browser gets the images directly from Planet and Vantor.

- If one of them doesn't answer, you still see the other.
- If your connection drops, you see the list that your device saved last, with its date.
- You can switch the pictures off. One can be 0.4 MB.
- The address contains the disaster, so you can send it to your team.

If Planet's or Vantor's own server is down, this page can't help.

## What else it can do

- **Other catalogs:** search a list of about 130 public catalogs, or paste a link. If a catalog has a search, you can choose an area, days and collections.
- **Public S3 folder:** see the image files in a public folder at Amazon and open the upload form for one.
- **File on your computer:** check your own drone or satellite image with QGIS before you upload it. The file and the report stay on your computer.
- **Your own map service:** turn its link into one for Tasking Manager, iD and JOSM.

## The Streamlit version

The [Streamlit app](https://stac-browser-wrapper.streamlit.app/) does the same work. It falls asleep after 12 hours without visitors, so start with the page. Use the app if a catalog doesn't open in the page. On 24 December 2026, 107 of 131 public catalogs opened in the page. 12 are online but don't let web pages read them, and 12 were gone or didn't answer.

## Who it is for

Mappers, disaster response teams and anyone who wants to share open imagery faster. To run it on your own computer instead, you need Python and two commands. See [Run](#run).

## Built by a non-programmer

I am not a skilled programmer. I knew the problem from my work, and I built this with AI help, mostly the free version of ChatGPT. If you have a small problem that slows you down, start with the tools you already have.

Found a problem or have an idea? [Open an issue](https://github.com/adiatmad/stac-browser-wrapper/issues).

---

# Technical details

**The page** is `index.html`, `sw.js` and the folder `web/`: plain HTML, CSS and JavaScript without a build step. The rules are in `web/find.js`, `catalogs.js`, `folder.js` and `raster.js`. They must match `app.py`, and `tests/test_web_matches_app.py` compares both. The screens are `app.js` and `tools.js`. The [first spec](specs/020-emergency-page/spec.md) says why there are two versions, and the [second](specs/021-same-features/spec.md) lists every feature and what is different.

**The Streamlit app** is `app.py`. The rest of this document is about it.

## Disaster Data event catalogs (Planet and Vantor)

The **Disaster events** tab merges the live Planet and Vantor root catalogs into one list, newest first. Choosing an event loads its images, up to 250. Neither global root is crawled as a whole. Other STAC catalogs, public S3 folders, STAC API search and local file preparation are under **More tools**.

Planet Crisis Response imagery is licensed **CC-BY-NC-4.0** (© Planet Labs PBC). Planet's OpenStreetMap waiver covers imagery-derived data and vector contributions to OSM; it does not grant commercial reuse of the original imagery. Vantor Open Data imagery is also licensed **CC-BY-NC-4.0**. Review the source license and metadata in the OAM handoff before submitting.

The workbench uses an explicitly visual TIFF/COG for Planet display/OAM preparation. Analytic and quality-mask assets are not substituted when a visual asset is unavailable. For Tasking Manager, iD Editor and JOSM, the **Use in mapping tools** tab creates the tile links for Planet and Vantor disaster images, using HOT's tile service. HOT does not have every Planet image, so the app says how many a link covers. A link can cover all images, or only those from before or after the event. Images from other providers need a public HTTPS XYZ/TMS tile URL template (with `{z}` or `{zoom}`, `{x}`, and `{y}` placeholders). The source must already expose a tile service: a STAC catalog URL or COG asset URL alone is not a tile endpoint, and this app does not host or generate tiles.

## What it does

The application includes functionality for:

- resolving external STAC Browser URLs to their underlying STAC URLs;
- discovering public STAC catalogs and APIs from the OpenGeo geospatial-data-catalogs directory;
- querying STAC APIs through advertised GET Item Search links with optional WGS84 bbox, datetime, collection, and page-limit filters, capped at 1,000 items or 10 pages per search;
- showing each image as a card with its preview, capture date, cloud cover, license and duplicate status;
- reading STAC item metadata;
- extracting imagery title, sensor, provider, dates, license, bounding box, and geometry information;
- checking OpenAerialMap for existing imagery: uploads, and the images it takes from Planet, Vantor, Maxar and NOAA. It compares the provider's item ID, the link to the source, the area and the capture date (the same area on another day is shown as a note, not a duplicate);
- marking images from before or after the event, from the image's address, its own data or a [PRE] or [POST] mark in the title;
- filtering STAC items spatially;
- preparing OAM-oriented metadata fields;
- creating tile links for Tasking Manager, iD Editor and JOSM;
- displaying spatial information with Folium;
- discovering GeoTIFFs under public S3 Open Data prefixes;
- preparing OAM v2 remote-source handoffs without downloading the raster into the app;
- guiding local GeoTIFF preflight through copy-ready QGIS / OSGeo4W Shell commands and pasted GDAL reports.

## Requirements

Python and the packages listed in requirements.txt. The automated tests use Python 3.12.

## Run

    pip install -r requirements.txt
    streamlit run app.py

To run the tests:

    python -m unittest discover -s tests -p "test_*.py"
    node --test tests/web/find.test.mjs

Two more tests open the app and the page in a real browser. They need `pip install playwright` and `playwright install chromium`:

    python tests/ui_browser_smoke.py
    python tests/web_browser_smoke.py

## OpenAerialMap compatibility

The OAM handoff follows the current [OAM uploader integration contract](https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/README.md#integrating-an-external-system). Its documented fragment-prefill fields are title, provider, platform, license, acquisition_start, acquisition_end, sensor, contact, product_type, source_url, external_id, and external_url.

The current OAM STAC extension is [v0.4.0](https://docs.imagery.hotosm.org/oam/v0.4.0/schema.json). Its accepted license identifiers are CC-BY-4.0, CC-BY-SA-4.0, and CC-BY-NC-4.0. The uploader form uses display values such as CC-BY 4.0; its backend normalises these to the canonical identifiers. The local-file handoff deliberately omits source_url: a Windows path is not a public URL and must never be sent to OAM as one.

For a remote import, **Open upload form** passes the public HTTPS GeoTIFF URL as source_url and the STAC Item URL as external_url in the URL fragment. The current OAM uploader reads source_url from that fragment and automatically switches to remote-source confirmation mode; the user reviews metadata and confirms manually. A local file has no public source_url, so the **Prepare a local file** tool correctly opens the uploader's file-upload path instead.

## Local geospatial imagery → OAM workflow

**More tools → Prepare a local file** is report-driven. It works even when this Streamlit app is hosted because it never tries to open the user's local path or read raster bytes.

1. Paste the full raster path, for example `D:\orthobekasigeotiff.tif`.
2. On the Windows computer that contains the file, open QGIS / OSGeo4W Shell.
3. Run the single generated one-line command. It checks the GDAL version and COG driver, saves the complete raw JSON to `%USERPROFILE%\gdal-report.json`, copies the JSON to your clipboard, and prints the exact file size in bytes. The GDAL diagnostics run independently. Report generation must succeed; if clipboard copying fails, the command prints a warning but still reports the exact file size.
4. Return to Streamlit and paste the clipboard contents directly into the report box. Do not paste through Word, ChatGPT, or another editor. If clipboard copying fails, open `%USERPROFILE%\gdal-report.json` in File Explorer, open it with Notepad, and copy its contents. Enter the exact byte count printed by the command.
5. Review the GDAL report and OAM checks: report-to-path match, affine georeferencing, dimensions, CRS, bands/types, per-band NoData, extent, compression, overviews, product type, decoded-size estimate, and the upstream default 100 GiB upload ceiling.
6. If the input is not a GeoTIFF or has no declared CRS, the app can generate a separate plain GeoTIFF copy command. It does not force compression or create overviews, so the result may be much larger—especially from a compressed source. It never guesses a CRS; `-a_srs` is included only after the user supplies a verified EPSG code. The command refuses to overwrite an existing output. If you create a converted output, repeat steps 1–5 for that file and check its size before upload.
7. Open the official [OAM uploader](https://upload.imagery.hotosm.org/), choose **Upload a file**, select the same local GeoTIFF you inspected, review any fields the uploader requires, and submit manually. The workbench does not ask you to complete a separate metadata form or upload the file itself.

### What OAM actually requires

The current upstream uploader defaults to a **100 GiB** upload ceiling for GeoTIFF input; deployments can override this setting. Its processing pipeline then validates the raster, creates a COG, extracts metadata, and registers the STAC Item. A prebuilt local COG is therefore **not required** when the source is already a valid GeoTIFF with a CRS. If the source is another raster format or needs a verified CRS assignment, the app generates a separate plain GeoTIFF copy command (no forced compression or overview generation). This may significantly increase output size, particularly from compressed sources; do not run unless necessary, and re-check the output's file size and report before upload. Do not convert a valid GeoTIFF just to create a local COG: OAM creates its own COG.

OAM's pipeline accepts visual, multispectral, SAR, elevation, and pseudocolor products. Three-band 8-bit imagery is detected as visual; a four-band image is only treated as visual when its fourth band is recognised as alpha. The pipeline keeps other products' native data and converts them losslessly. Eligible 8-bit RGB(A) visual imagery is converted to a JPEG quality-90 display COG; OAM retains the original upload separately.

The pipeline calculates GSD from the raster's pixel size and CRS and derives the published footprint from the raster mask or extent. The local handoff therefore does not ask the user to invent GSD or draw a STAC geometry. The acquisition date, producer, platform, title, and license still need human confirmation.

The decoded-size budget is deployment-configurable. Current upstream defaults are 130 GB for lossless conversion paths and approximately 288.9 GB for eligible lossy visual paths (130 / 0.45); the actual deployment may differ. The local workbench warns at 90 GiB and fails its default upload-size check above 100 GiB. The 100 GiB upload ceiling is separate from decoded size; treat it as the active default unless the OAM deployment operator confirms an override.

**Privacy and publication safeguards:** the user sends the pasted path, GDAL JSON report, and file size to the Streamlit app; the report may contain local paths and embedded metadata, so review it before pasting. Raster bytes remain on the user's computer. The OAM prefill URL contains metadata only, never a local path or local source_url. The app does not store OAM credentials, upload files, or publish imagery automatically.

## Notes

The public catalog directory is sourced from [OpenGeo's geospatial-data-catalogs](https://github.com/opengeos/geospatial-data-catalogs) project and is loaded only when requested. API pagination follows GET links only and stops at the visible 1,000-item / 10-page safety cap. Its public-access flag describes catalog discovery, not the license or availability of every linked asset. The app does not infer licensing or bypass authentication. STAC API search uses only an advertised HTTPS GET search link and the core bbox, datetime, collections, and limit parameters; POST-only search and provider-specific extensions are not assumed.

The application communicates with external STAC and OAM services. Network availability and changes to those services can affect results.

## License

See LICENSE.

## AI-Assisted Development

This project was developed and/or maintained with AI assistance. AI was used to support parts of the design, implementation, documentation, and/or maintenance workflow. The human maintainer remains responsible for reviewing, validating, and approving the project's code and outputs.
