# OAM local raster preparation: safe defaults

## Problem
The local workflow generated a COG copy with forced DEFLATE compression and average overviews even when OAM does not require a local COG. That could make the local file unexpectedly larger. File-size warnings only failed above the 100 GiB default and did not warn when near it.

## Outcome
Analyze the original raster first. Recommend uploading the original GeoTIFF when it passes preflight. Generate a separate conversion command only when format/CRS correction is needed. Warn early about approaching upload limits and never claim conversion reduces file size.

## Acceptance criteria
- A suitable GeoTIFF with declared CRS and usable geotransform is recommended as-is; no local COG generation is offered solely for OAM.
- Generated conversion creates a separate non-overwriting GeoTIFF, with BigTIFF safety, and does not force DEFLATE compression or overview resampling.
- The UI prominently warns that a plain uncompressed conversion can grow substantially, and asks users to inspect the output report and exact size before uploading.
- Default upload limit remains 100 GiB (100 * 1024^3 bytes), deployment overrides remain explicit.
- Files >=90 GiB and <=100 GiB receive a near-limit warning; files >100 GiB fail by default; missing size remains warning.
- Decoded-size eligibility matches current upstream OAM loss factor (0.45), not stale 0.6.
- The initial OSGeo4W preflight is presented as one copy-ready command that checks GDAL/COG support, writes and copies the JSON report, and prints the exact source size.
- No local raster bytes are uploaded; user explicitly uploads manually.

## Verification
Focused unit tests for command generation and file-size boundary behavior; run repository test suite and CI. Real QGIS/OSGeo4W execution and actual imagery conversion remain external acceptance checks.

## Non-goals
No auto-upload, no lossy compression command, no new dependencies, no guarantee of OAM acceptance.
