# STAC Browser Wrapper

A Streamlit application for working with STAC imagery metadata and preparing information for HOT OpenAerialMap (OAM) workflows.

## What it does

The application includes functionality for:

- resolving external STAC Browser URLs to their underlying STAC URLs;
- discovering public STAC catalogs and APIs from the OpenGeo geospatial-data-catalogs directory;
- querying STAC APIs through advertised GET Item Search links with optional WGS84 bbox, datetime, collection, and page-limit filters, capped at 1,000 items or 10 pages per search;
- showing thumbnail assets when a STAC Item explicitly advertises one;
- reading STAC item metadata;
- extracting imagery title, sensor, provider, dates, license, bounding box, and geometry information;
- checking OpenAerialMap for possible existing imagery using provider item IDs and spatial overlap;
- filtering STAC items spatially;
- preparing OAM-oriented metadata fields;
- displaying spatial information with Folium;
- discovering GeoTIFFs under public S3 Open Data prefixes;
- preparing OAM v2 remote-source handoffs without downloading the raster into the app;
- preparing local rasters with copy-ready QGIS / OSGeo4W Shell commands, pasted GDAL reports, and OAM-oriented preflight checks;

## Requirements

Python 3 and the packages listed in requirements.txt.

## Run

    pip install -r requirements.txt
    streamlit run app.py

## OpenAerialMap compatibility

The OAM handoff follows the current [uploader integration contract](https://github.com/hotosm/openaerialmap/blob/main/backend/uploader-api/README.md#integrating-an-external-system). The local workflow opens the official uploader directly; it does not build a metadata-prefill URL or send a Windows path as `source_url`.

The current OAM STAC extension is [v0.3.0](https://docs.imagery.hotosm.org/oam/v0.3.0/schema.json). The official uploader remains responsible for collecting required metadata, validating the selected local file, creating the published COG, and registering the STAC Item. Local preflight results are advisory and do not guarantee upload acceptance.

## Local preparation → OAM workflow

The **Local preparation** tab generates commands for QGIS / OSGeo4W Shell on the Windows computer that contains the raster. The hosted Streamlit app does not need GDAL, open the local path, receive raster bytes, or upload imagery.

1. Paste the full absolute Windows path to the source raster.
2. Open QGIS / OSGeo4W Shell on the computer that contains the file. Copy and run the single generated command. It checks the GDAL version and COG driver, saves the complete `gdalinfo -json` report to `%USERPROFILE%\gdal-report.json`, copies the report to your clipboard, and prints the exact source file size in bytes.
3. Paste the JSON report from your clipboard and enter the byte count printed by the command. If clipboard copying fails, open `%USERPROFILE%\gdal-report.json` in Notepad and copy its complete contents.
4. The app checks the report against the entered path, then displays dimensions, CRS, affine georeferencing, bands and NoData values, compression, decoded-size guidance, and product-aware OAM checks.
5. A GeoTIFF with a declared CRS can be uploaded as-is. OAM creates its own published COG; a local COG is optional. If conversion is required, the app generates a separate non-overwriting command. A missing CRS requires an EPSG code verified by you; `-a_srs` assigns that CRS and does not reproject.
6. Reinspect any converted output by repeating the path/report steps. Once the report passes and the source file size is verified, open the official [OAM uploader](https://upload.imagery.hotosm.org/) and select the local file yourself.

The default OAM uploader limit is 100 GiB and may be overridden by deployment configuration. An unknown file size blocks the handoff. These checks are preliminary, not a guarantee of OAM acceptance. No local path or \`source_url\` is sent to OAM.

## Notes

The public catalog directory is sourced from [OpenGeo's geospatial-data-catalogs](https://github.com/opengeos/geospatial-data-catalogs) project and is loaded only when requested. API pagination follows GET links only and stops at the visible 1,000-item / 10-page safety cap. Its public-access flag describes catalog discovery, not the license or availability of every linked asset. The app does not infer licensing or bypass authentication. STAC API search uses only an advertised HTTPS GET search link and the core bbox, datetime, collections, and limit parameters; POST-only search and provider-specific extensions are not assumed.

The application communicates with external STAC and OAM services. Network availability and changes to those services can affect results.

## License

See LICENSE.

## AI-Assisted Development

This project was developed and/or maintained with AI assistance. AI was used to support parts of the design, implementation, documentation, and/or maintenance workflow. The human maintainer remains responsible for reviewing, validating, and approving the project's code and outputs.
