import streamlit as st
import streamlit_shadcn_ui as ui
import requests
from urllib.parse import urlparse, unquote, urljoin
import re
import io
import csv
import json
import os
import ntpath
import math
from pathlib import Path
from datetime import date, datetime, timezone
import time
from html import escape
import folium
from folium.plugins import Draw
from streamlit_folium import st_folium
from shapely.geometry import box, shape
from typing import Any
from urllib.parse import quote, urlencode, urlsplit, urlunsplit, parse_qsl
import xml.etree.ElementTree as ET

OAM_UPLOAD_URL = "https://upload.imagery.hotosm.org/"
SPACE_EYE_LICENSE = "CC-BY-4.0"
SPACE_EYE_PROVIDER = "SI Imaging Services"
SPACE_EYE_PLATFORM = "satellite"
SPACE_EYE_SENSOR = "SpaceEye-T"
SPACE_EYE_BUCKET = "st-vvhr-opendata"
SPACE_EYE_VERIFIED_ARCHIVE_KEY = (
    "disasters/Flood in Nepal (Disasters Charter Activation 1052), 2026/"
    "1st/ST1_20260830_043751_SEN_SSI1_001.zip"
)
SPACE_EYE_VERIFIED_ARCHIVE_MEMBER = (
    "ST1_20260830_043751_SEN_SSI1_001/"
    "IMG_01_ST1_PMS/"
    "IMG_ST1_202608300437518_PMS_SEN_LWO_202608_03698_001.TIF"
)
SPACE_EYE_VERIFIED_TIFF_DATETIME = "2026-08-30 04:37:53"

PLANET_DISASTER_CATALOG_URL = "https://data.source.coop/planet/disasterdata/catalog.json"
PLANET_DISASTER_LICENSE = "CC-BY-NC-4.0"
PLANET_DISASTER_PROVIDER = "Planet Labs PBC"
PLANET_DISASTER_MAX_ITEMS = 250
TILE_URL_WARNING_THRESHOLD = 7000
VANTOR_OPEN_DATA_CATALOG_URL = "https://vantor-opendata.s3.amazonaws.com/events/catalog.json"
VANTOR_OPEN_DATA_LICENSE = "CC-BY-NC-4.0"
VANTOR_OPEN_DATA_PROVIDER = "Vantor"

_S3_WEBSITE_RE = re.compile(
    r"^https?://(?P<bucket>[^./]+)\.s3-website[.-](?P<region>[a-z0-9-]+)\.amazonaws\.com/?$",
    re.IGNORECASE,
)


def parse_s3_browser_url(browser_url: str) -> tuple[str | None, str | None, str | None]:
    """Return (bucket, region, prefix) from an AWS S3 website browser URL."""
    parts = urlsplit((browser_url or "").strip())
    match = _S3_WEBSITE_RE.match(f"{parts.scheme}://{parts.netloc}{parts.path}")
    if not match:
        return None, None, None

    prefix = ""
    fragment = parts.fragment
    if fragment.startswith("prefix="):
        prefix = unquote(fragment[len("prefix="):])
    return match.group("bucket"), match.group("region"), prefix


def list_public_s3_objects(
    bucket: str, region: str, prefix: str, timeout: int = 30
) -> list[dict]:
    """List public S3 objects under a prefix using ListObjectsV2."""
    import requests

    endpoint = f"https://{bucket}.s3.{region}.amazonaws.com/"
    objects: list[dict] = []
    token: str | None = None

    while True:
        params = {"list-type": "2", "prefix": prefix}
        if token:
            params["continuation-token"] = token

        response = requests.get(endpoint, params=params, timeout=timeout)
        response.raise_for_status()
        root = ET.fromstring(response.text)
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}

        for node in root.findall("s3:Contents", ns):
            key = node.findtext("s3:Key", default="", namespaces=ns)
            if not key:
                continue
            size = node.findtext("s3:Size", default="", namespaces=ns)
            modified = node.findtext("s3:LastModified", default="", namespaces=ns)
            objects.append(
                {
                    "key": key,
                    "size_bytes": int(size) if size else None,
                    "last_modified": modified,
                }
            )

        truncated = root.findtext("s3:IsTruncated", default="false", namespaces=ns)
        token = root.findtext(
            "s3:NextContinuationToken", default="", namespaces=ns
        ) or None
        if truncated.lower() != "true" or not token:
            return objects


def classify_s3_source_objects(
    objects: list[dict], exclude_masks_lineage: bool = True
) -> str:
    """Classify a public S3 prefix by the object types it actually exposes.

    DIRECT_RASTER means a public TIFF object URL is exposed and can receive the
    OAM direct-source handoff. ARCHIVE_ONLY means an archive object is exposed
    but no direct TIFF object is exposed by the listing; the archive may still
    contain TIFF imagery.
    EMPTY means no supported raster/archive object was found.
    """
    tiffs = filter_tiff_objects(objects, exclude_masks_lineage)
    if tiffs:
        return "DIRECT_RASTER"
    if any(str(obj.get("key", "")).lower().endswith(".zip") for obj in objects):
        return "ARCHIVE_ONLY"
    return "EMPTY"


def filter_tiff_objects(
    objects: list[dict], exclude_masks_lineage: bool = True
) -> list[dict]:
    """Keep GeoTIFF objects and optionally exclude common QA sidecars."""
    result = []
    for obj in objects:
        key = obj.get("key", "")
        upper = key.upper()
        if not key.lower().endswith((".tif", ".tiff")):
            continue
        if exclude_masks_lineage and ("/MASKS/" in upper or "/LINEAGE/" in upper):
            continue
        result.append(obj)
    return result


def public_s3_object_url(bucket: str, region: str, key: str) -> str:
    """Build the public HTTPS URL for an S3 object."""
    return f"https://{bucket}.s3.{region}.amazonaws.com/{quote(key, safe='/')}"


def build_remote_vsizip_path(archive_url: str, member_path: str | None = None) -> str:
    """Build a GDAL /vsizip//vsicurl/ path for a public ZIP object.

    This is a read-only access path: GDAL can stream a selected member from
    the remote archive without this app downloading or extracting the archive.
    The member path is optional so callers can first inspect the archive.
    """
    base = f"/vsizip//vsicurl/{archive_url}"
    if member_path:
        return f"{base}/{member_path.lstrip('/')}"
    return base


def spaceeye_verified_archive_member(archive_key: str) -> str | None:
    """Return the verified TIFF member for the known SpaceEye-T sample archive.

    The member path is evidence-backed for this specific public object only;
    it is not a generic ZIP extraction rule.
    """
    if archive_key == SPACE_EYE_VERIFIED_ARCHIVE_KEY:
        return SPACE_EYE_VERIFIED_ARCHIVE_MEMBER
    return None


def build_archive_proxy_url(
    proxy_base_url: str, archive_url: str, member_path: str
) -> str:
    """Build the public HTTPS URL served by the deployed archive proxy.

    This is only an OAM source URL when the proxy itself is publicly reachable
    by OAM. The proxy streams the selected ZIP member using HTTP Range requests
    rather than exposing a GDAL virtual path.
    """
    base = proxy_base_url.rstrip("/")
    query = urlencode({"archive_url": archive_url, "member": member_path}, quote_via=quote)
    return f"{base}/tiff?{query}"


def format_bytes(size: int | None) -> str:
    if size is None:
        return ""
    value = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024 or unit == "TB":
            return f"{int(value)} B" if unit == "B" else f"{value:.2f} {unit}"
        value /= 1024
    return ""


def build_oam_prefill_url(
    *,
    title: str,
    source_url: str,
    provider: str | None = None,
    platform: str | None = None,
    sensor: str | None = None,
    license: str | None = None,
    acquisition_start: str | None = None,
    acquisition_end: str | None = None,
    external_id: str | None = None,
    external_url: str | None = None,
) -> str:
    """Build the documented OAM uploader fragment prefill URL.

    Only evidence-backed fields should be passed. In particular, acquisition
    dates must not be inferred from S3 LastModified unless the source documents
    that field as an acquisition timestamp.
    """
    license_values = {
        "CC-BY-4.0": "CC-BY 4.0",
        "CC-BY-SA-4.0": "CC BY-SA 4.0",
        "CC-BY-NC-4.0": "CC BY-NC 4.0",
        "CC-BY 4.0": "CC-BY 4.0",
        "CC BY-SA 4.0": "CC BY-SA 4.0",
        "CC BY-NC 4.0": "CC BY-NC 4.0",
    }
    fields = {
        "title": title,
        "source_url": source_url,
        "provider": provider,
        "platform": platform,
        "license": license_values.get(license),
        "sensor": sensor,
        "acquisition_start": acquisition_start,
        "acquisition_end": acquisition_end,
        "external_id": external_id,
        "external_url": external_url,
    }
    clean = {k: v for k, v in fields.items() if v not in (None, "")}
    return OAM_UPLOAD_URL + "#" + urlencode(clean, quote_via=quote)


def spaceeye_oam_prefill(
    *, key: str, object_url: str, source_browser_url: str
) -> str:
    """Create a reviewed OAM handoff for SpaceEye-T open-data imagery."""
    filename = key.rsplit("/", 1)[-1]
    return build_oam_prefill_url(
        title=f"SpaceEye-T {filename}",
        source_url=object_url,
        provider=SPACE_EYE_PROVIDER,
        platform=SPACE_EYE_PLATFORM,
        sensor=SPACE_EYE_SENSOR,
        license=SPACE_EYE_LICENSE,
        external_id=f"spaceeye-t:{key}",
        external_url=source_browser_url,
    )


def public_s3_oam_prefill(
    *, bucket: str, key: str, object_url: str, source_browser_url: str
) -> str:
    """Create the handoff for a public S3 file.

    Only SpaceEye-T's own bucket gets its provider and license. Other buckets
    do not state theirs, so those fields stay empty.
    """
    if bucket == SPACE_EYE_BUCKET:
        return spaceeye_oam_prefill(
            key=key, object_url=object_url, source_browser_url=source_browser_url
        )
    return build_oam_prefill_url(
        title=key.rsplit("/", 1)[-1],
        source_url=object_url,
        external_id=f"{bucket}:{key}",
        external_url=source_browser_url,
    )

# ---------- Inlined imagery validation helpers ----------
STATUS_ORDER = {"PASS": 0, "WARN": 1, "FAIL": 2}

def metadata_value(info: dict[str, Any], domain: str, key: str) -> str | None:
    metadata = info.get("metadata") or {}
    values = metadata.get(domain) or {}
    value = values.get(key)
    return str(value) if value is not None else None

def first_band(info: dict[str, Any]) -> dict[str, Any]:
    bands = info.get("bands") or []
    return bands[0] if bands else {}

def band_types(info: dict[str, Any]) -> list[str]:
    return [str(b.get("type", "")) for b in info.get("bands") or []]

def color_interpretations(info: dict[str, Any]) -> list[str]:
    return [str(b.get("colorInterpretation", "")).lower() for b in info.get("bands") or []]

def has_overviews(info: dict[str, Any]) -> bool:
    bands = info.get("bands") or []
    return bool(bands) and all(bool(b.get("overviews")) for b in bands)

def is_tiled(info: dict[str, Any]) -> bool:
    size = info.get("size") or []
    band = first_band(info)
    block = band.get("block") or []
    if len(size) != 2 or len(block) != 2:
        return False
    # A block smaller than the full raster is normally tiled. We deliberately
    # do not require 256x256 or 512x512: COG-compatible block sizes vary.
    return block[0] < size[0] and block[1] < size[1]

def crs_present(info: dict[str, Any]) -> bool:
    cs = info.get("coordinateSystem")
    return bool(cs and (cs.get("wkt") or cs.get("projjson")))

def bounds_summary(info: dict[str, Any]) -> dict[str, Any]:
    corners = info.get("cornerCoordinates") or {}
    return {
        "upperLeft": corners.get("upperLeft"),
        "lowerRight": corners.get("lowerRight"),
        "wgs84Extent": info.get("wgs84Extent"),
    }

def add_check(checks: list[dict[str, Any]], status: str, name: str, detail: str) -> None:
    checks.append({"status": status, "name": name, "detail": detail})

def parse_gdalinfo_text(text: str) -> dict[str, Any]:
    """Parse standard plain-text gdalinfo output without requiring JSON."""
    import re

    raw = text.strip()
    if not raw:
        raise ValueError("No gdalinfo output was provided.")

    def search(pattern: str, flags: int = re.MULTILINE):
        return re.search(pattern, raw, flags)

    driver_match = search(r"^Driver:\s*([^/\r\n]+)")
    driver = driver_match.group(1).strip() if driver_match else ""

    size_match = search(r"^Size is\s+(\d+)\s*,\s*(\d+)")
    size = [int(size_match.group(1)), int(size_match.group(2))] if size_match else None

    crs_present_text = bool(search(r"^Coordinate System is:\s*$", re.MULTILINE))
    epsg_match = search(r'ID\["EPSG",\s*(\d+)\]')
    epsg = int(epsg_match.group(1)) if epsg_match else None

    block_matches = re.findall(
        r"^Band\s+(\d+)\s+Block=(\d+)x(\d+)\s+Type=([^,\r\n]+),\s*ColorInterp=([^\r\n]+)",
        raw,
        re.MULTILINE,
    )
    bands: list[dict[str, Any]] = []
    for number, bx, by, dtype, color in block_matches:
        bands.append({
            "band": int(number),
            "block": [int(bx), int(by)],
            "type": dtype.strip(),
            "colorInterpretation": color.strip(),
            "overviews": [],
        })

    # Plain gdalinfo prints overview dimensions on the line after each band.
    # Attach them by walking band sections rather than assuming a fixed count.
    sections = re.split(r"(?=^Band\s+\d+\s+)", raw, flags=re.MULTILINE)[1:]
    for band, section in zip(bands, sections):
        overview_match = re.search(r"^\s*Overviews:\s*(.+)$", section, re.MULTILINE)
        if overview_match:
            band["overviews"] = [x.strip() for x in overview_match.group(1).split(",") if x.strip()]

    wgs_match = search(
        r"^(?:Upper Left|Lower Left|Upper Right|Lower Right)\s+\([^\r\n]+\)"
    )
    has_corners = bool(wgs_match)

    image_structure = "\\n".join(
        f"{key}={value}" for key, value in re.findall(
            r"^\s+(LAYOUT|COMPRESSION)=([^\s\r\n]+)",
            raw,
            re.MULTILINE,
        )
    )
    layout_match = re.search(r"LAYOUT=([^\\s\\r\\n]+)", image_structure)
    compression_match = re.search(r"COMPRESSION=([^\\s\\r\\n]+)", image_structure)

    return {
        "driverShortName": driver,
        "size": size,
        "coordinateSystem": {
            "wkt": "present" if crs_present_text else "",
            "epsg": epsg,
        } if crs_present_text else None,
        "bands": bands,
        "cornerCoordinates": {"present": True} if has_corners else {},
        "wgs84Extent": {"epsg": epsg} if has_corners and epsg == 4326 else ({"present": True} if has_corners and crs_present_text else None),
        "metadata": {
            "IMAGE_STRUCTURE": {
                "LAYOUT": layout_match.group(1) if layout_match else "",
                "COMPRESSION": compression_match.group(1) if compression_match else "",
            }
        },
    }

def validate_info(info: dict[str, Any]) -> dict[str, Any]:
    """Validate already-collected gdalinfo JSON without touching the raster."""
    driver = str(info.get("driverShortName") or info.get("driver", ""))
    bands_data = info.get("bands") or []
    summary = {
        "file": "", "extension": "", "driver": driver, "size": info.get("size"),
        "bands": len(bands_data), "bandTypes": band_types(info),
        "colorInterpretations": color_interpretations(info), "crsPresent": crs_present(info),
        "isTiled": is_tiled(info), "hasOverviews": has_overviews(info),
        "cogLayout": metadata_value(info, "IMAGE_STRUCTURE", "LAYOUT"),
        "compression": metadata_value(info, "IMAGE_STRUCTURE", "COMPRESSION"),
        "bounds": bounds_summary(info),
    }
    checks: list[dict[str, Any]] = []
    d = driver.upper(); ext = ""; bands = summary["bands"]; types = summary["bandTypes"]; colors = summary["colorInterpretations"]
    add_check(checks, "PASS" if d == "GTIFF" else "WARN", "GeoTIFF driver", "GDAL reports GTiff." if d == "GTIFF" else f"GDAL reports {d or 'unknown'}; conversion to GeoTIFF is recommended.")
    add_check(checks, "PASS" if crs_present(info) else "FAIL", "CRS", "A coordinate reference system is present." if crs_present(info) else "No CRS was reported by GDAL.")
    size = info.get("size") or []
    if len(size) == 2 and bands_data:
        width, height = size
        bytes_per_sample = {"BYTE": 1, "UINT8": 1, "INT8": 1, "UINT16": 2, "INT16": 2, "UINT32": 4, "INT32": 4, "FLOAT32": 4, "FLOAT64": 8}
        first_size = bytes_per_sample.get((band_types(info)[0] if band_types(info) else "").upper())
        if first_size:
            decoded_gb = (width * height * len(bands_data) * first_size) / 1e9
            add_check(checks, "PASS" if decoded_gb <= 130 else "FAIL", "OAM decoded size", f"Estimated decoded size is {decoded_gb:.1f} GB (current OAM validation limit: 130 GB)." if decoded_gb <= 130 else f"Estimated decoded size is {decoded_gb:.1f} GB, above the current OAM validation limit of 130 GB.")
        else:
            add_check(checks, "WARN", "OAM decoded size", "Could not estimate decoded size because the pixel type is unknown.")
    else:
        add_check(checks, "WARN", "OAM decoded size", "Could not estimate decoded size from the supplied GDAL output.")
    add_check(checks, "PASS" if bands in (3, 4) else "FAIL", "Band count", f"{bands} bands; suitable for visual RGB/RGBA imagery." if bands in (3,4) else f"Found {bands} bands; visual target expects 3 RGB or 4 RGBA bands.")
    add_check(checks, "PASS" if types and all(t.upper() == "BYTE" for t in types) else "WARN", "Pixel type", "All bands are Byte/uint8." if types and all(t.upper() == "BYTE" for t in types) else f"Band types are {types or 'unknown'}; verify this is visual RGB/RGBA data.")
    rgb_ok = colors[:3] == ["red", "green", "blue"]
    alpha_ok = bands == 4 and len(colors) >= 4 and colors[3] in {"alpha", "undefined"}
    add_check(checks, "PASS" if rgb_ok and (bands == 3 or alpha_ok) else "WARN", "Color interpretation", "Bands are consistent with RGB/RGBA imagery." if rgb_ok and (bands == 3 or alpha_ok) else f"GDAL reports {colors or 'unknown'}; verify the bands.")
    add_check(checks, "PASS" if str(summary["cogLayout"]).upper() == "COG" else "WARN", "COG layout", "GDAL reports IMAGE_STRUCTURE LAYOUT=COG." if str(summary["cogLayout"]).upper() == "COG" else "Not reported as COG; the generated local output can create a COG.")
    add_check(checks, "PASS" if summary["isTiled"] else "WARN", "Internal tiling", "Raster blocks are tiled." if summary["isTiled"] else "Raster is not reported as internally tiled.")
    add_check(checks, "PASS" if summary["hasOverviews"] else "WARN", "Overviews", "All bands contain overviews." if summary["hasOverviews"] else "One or more bands have no reported overviews.")
    add_check(checks, "PASS" if summary["bounds"]["wgs84Extent"] else "WARN", "Geographic extent", "GDAL produced a WGS84 extent." if summary["bounds"]["wgs84Extent"] else "No WGS84 extent was reported; inspect georeferencing.")
    overall = max((STATUS_ORDER[x["status"]] for x in checks), default=2)
    return {"status": {0:"PASS",1:"WARN",2:"FAIL"}[overall], "summary": summary, "checks": checks}

def build_oam_recommendation(info: dict[str, Any], input_path: str, source_epsg: int | None = None, output_path: str | None = None) -> dict[str, Any]:
    """Return a conservative local target for OAM visual RGB/RGBA imagery."""
    bands = len(info.get("bands") or [])
    types = band_types(info)
    issues: list[str] = []
    if bands not in (3, 4):
        issues.append(f"Expected 3 or 4 bands for visual imagery; found {bands}.")
    if types and not all(t.upper() == "BYTE" for t in types):
        issues.append(f"Visual target normally uses Byte/uint8; found {types}.")
    if not crs_present(info) and source_epsg is None:
        issues.append("CRS is missing; supply the correct source EPSG before generating the command.")
    output_path = output_path or str(Path(input_path).with_name(Path(input_path).stem + "_oam_ready.tif"))
    command = None
    if not issues:
        # Never silently replace a pre-existing user file.
        quoted_output = "'" + output_path.replace("'", "''") + "'"
        guard = (
            f"$out={quoted_output}; "
            "if (Test-Path -LiteralPath $out) { "
            "throw 'Output already exists; choose a different output path.' }; "
        )
        if source_epsg:
            command = (guard + f'gdalwarp -s_srs EPSG:{int(source_epsg)} -of COG '
                       f'-co COMPRESS=DEFLATE "{input_path}" "$out"')
        else:
            command = guard + f'gdal_translate -of COG -co COMPRESS=DEFLATE "{input_path}" "$out"'
    return {"ready": not issues, "issues": issues, "output": output_path, "command": command,
            "notes": ["Creates a new file and does not overwrite the source.",
                      "Uses lossless DEFLATE so RGB and RGBA are preserved.",
                      "COG is a local output target; OAM may still perform server-side validation/transcoding."]}


# ---------- Local GDAL / OAM imagery workbench ----------
OAM_SUPPORTED_PRODUCTS = ("visual", "multispectral", "sar", "elevation", "pseudocolor")
OAM_SUPPORTED_PLATFORMS = ("kite", "balloon", "uav", "aircraft", "satellite")
OAM_MAX_UPLOAD_BYTES = 100 * 1024**3


def parse_oam_gdalinfo_report(report_text: str) -> dict[str, Any]:
    """Parse the complete JSON report produced by gdalinfo -json."""
    raw = str(report_text or "").strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = raw.split("\n", 1)[1] if "\n" in raw else ""
        if raw.rstrip().endswith(fence):
            raw = raw.rstrip()[:-3].strip()
    try:
        info = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "The report is not complete GDAL JSON. Run the generated gdalinfo -json command, "
            "paste the clipboard contents, and submit the complete report."
        ) from exc
    if not isinstance(info, dict) or not isinstance(info.get("size"), list) or not isinstance(info.get("bands"), list):
        raise ValueError("The GDAL JSON report is incomplete: raster dimensions and bands are missing.")
    if len(info["size"]) != 2 or not info["bands"]:
        raise ValueError("GDAL did not report a usable raster with dimensions and at least one band.")
    return info


def suggest_oam_product_type(info: dict[str, Any]) -> str:
    """Mirror OAM's metadata-based product detection without inspecting pixels."""
    bands = info.get("bands") or []
    types = [str(b.get("type", "")).upper() for b in bands]
    colors = [str(b.get("colorInterpretation", "")).lower() for b in bands]
    if len(bands) == 1 and colors == ["palette"]:
        return "pseudocolor"
    if len(bands) == 1 and types and types[0].startswith("FLOAT"):
        return "elevation"
    if len(bands) == 3 and types and all(t in {"BYTE", "UINT8"} for t in types):
        return "visual"
    if (
        len(bands) == 4
        and types
        and all(t in {"BYTE", "UINT8"} for t in types)
        and len(colors) > 3
        and colors[3] == "alpha"
    ):
        return "visual"
    return "multispectral"


def _normalise_windows_path(path: str) -> str:
    """Normalise a Windows path for case-insensitive report/path comparison."""
    value = str(path or "").strip().strip('"').replace("/", "\\")
    if value.startswith("\\\\?\\"):
        value = value[4:]
    return ntpath.normcase(ntpath.normpath(value))


def gdal_report_matches_path(info: dict[str, Any], expected_path: str) -> bool | None:
    """Return whether gdalinfo identifies the pasted path; None if it omits paths."""
    candidates = [info.get("description")]
    files = info.get("files") or []
    if isinstance(files, list):
        candidates.extend(files)
    expected = _normalise_windows_path(expected_path)
    reported = [
        _normalise_windows_path(candidate)
        for candidate in candidates
        if isinstance(candidate, str) and ntpath.isabs(candidate)
    ]
    if not reported:
        return None
    return expected in reported


def has_usable_geotransform(info: dict[str, Any]) -> bool:
    """Check that GDAL reported a finite, non-singular affine pixel transform."""
    transform = info.get("geoTransform")
    if not isinstance(transform, list) or len(transform) != 6:
        return False
    try:
        values = [float(value) for value in transform]
    except (TypeError, ValueError):
        return False
    if not all(math.isfinite(value) for value in values):
        return False
    determinant = values[1] * values[5] - values[2] * values[4]
    return determinant != 0.0


def build_osgeo4w_commands(path: str) -> dict[str, str]:
    """Build copy-ready OSGeo4W Shell commands; never access the local path here."""
    source = str(path or "").strip().strip('"')
    if not source:
        raise ValueError("Paste the full raster path first.")
    if not ntpath.isabs(source):
        raise ValueError("Use the full absolute Windows path copied from File Explorer.")
    quoted = '"' + source + '"'
    powershell_path = source.replace("'", "''")
    report_path = r'"%USERPROFILE%\gdal-report.json"'
    version = "gdalinfo --version"
    cog_driver = "gdalinfo --format COG"
    report_file = f"gdalinfo -json {quoted} > {report_path}"
    copy_report = f"clip < {report_path}"
    size = (
        'powershell -NoProfile -Command "(Get-Item -LiteralPath '
        + "'"
        + powershell_path
        + "'"
        + ').Length"'
    )
    # OSGeo4W Shell is a Windows command shell. Report generation is required;
    # clipboard failure warns but must not suppress the exact file-size output.
    run_all = (
        f"{version} & {cog_driver} & {report_file} "
        f"&& ({copy_report} || echo WARNING: clipboard copy failed) && {size}"
    )
    return {
        "version": version,
        "cog_driver": cog_driver,
        "report_file": report_file,
        "copy_report": copy_report,
        "open_report": f"notepad {report_path}",
        "size": size,
        "run_all": run_all,
    }


def build_oam_tiff_copy_command(source_path: str, output_path: str, epsg: str = "") -> str:
    """Build a non-overwriting GeoTIFF copy command, assigning CRS only when confirmed."""
    source = str(source_path or "").strip().strip('"')
    output = str(output_path or "").strip().strip('"')
    if not source or not output:
        raise ValueError("Both source and output paths are required.")
    if not ntpath.isabs(source):
        raise ValueError("Use a full absolute Windows source path.")
    if not ntpath.isabs(output):
        raise ValueError("Use a full absolute Windows output path.")
    if ntpath.normcase(ntpath.normpath(source)) == ntpath.normcase(ntpath.normpath(output)):
        raise ValueError("The output path must differ from the source path.")
    epsg_code = str(epsg or "").strip()
    if epsg_code and not re.fullmatch(r"\d{3,6}", epsg_code):
        raise ValueError("Enter only a verified numeric EPSG code.")
    # A plain GeoTIFF copy avoids forced compression and overview generation;
    # OAM creates its own COG after ingestion. Converted size still must be checked.
    args = ["gdal_translate", "-of", "GTiff", "-co", "BIGTIFF=IF_SAFER"]
    if epsg_code:
        args.extend(["-a_srs", f"EPSG:{epsg_code}"])
    args.extend(['"' + source + '"', '"' + output + '"'])
    command = " ".join(args)
    return (
        'if exist "' + output + '" '
        + '(echo ERROR: output already exists; choose a different output path) '
        + 'else (' + command + ')'
    )


def build_osgeo4w_verify_commands(path: str) -> dict[str, str]:
    """Build the same report and file-size commands for a converted output."""
    return build_osgeo4w_commands(path)


def _local_decoded_bytes(info: dict[str, Any]) -> int | None:
    """Mirror OAM's validator: first-band dtype multiplied by the band count."""
    sizes = {
        "BYTE": 1, "UINT8": 1, "INT8": 1, "UINT16": 2, "INT16": 2,
        "UINT32": 4, "INT32": 4, "FLOAT32": 4, "FLOAT64": 8,
        "CINT16": 4, "CINT32": 8, "CFLOAT32": 8, "CFLOAT64": 16,
    }
    width, height = (info.get("size") or [0, 0])[:2]
    bands = info.get("bands") or []
    if not width or not height or not bands:
        return None
    bytes_per_sample = sizes.get(str(bands[0].get("type", "")).upper())
    if bytes_per_sample is None:
        return None
    return int(width) * int(height) * len(bands) * bytes_per_sample


def validate_local_oam_raster(
    info: dict[str, Any], product_type: str, file_size_bytes: int | None = None
) -> dict[str, Any]:
    """Apply current OAM product-aware raster checks without guessing semantics."""
    checks: list[dict[str, str]] = []

    def check(status: str, name: str, detail: str) -> None:
        checks.append({"status": status, "name": name, "detail": detail})

    driver = str(info.get("driverShortName") or info.get("driver") or "")
    bands = info.get("bands") or []
    types = [str(b.get("type", "")).upper() for b in bands]
    colors = [str(b.get("colorInterpretation", "")).lower() for b in bands]
    crs = info.get("coordinateSystem") or {}
    crs_ok = bool(crs.get("wkt") or crs.get("projjson") or crs.get("id"))
    width, height = (info.get("size") or [0, 0])[:2]
    product = str(product_type or "").lower()

    check("PASS" if driver.upper() == "GTIFF" else "FAIL", "GeoTIFF driver",
          f"GDAL driver is {driver or 'unknown'}." if driver.upper() == "GTIFF" else f"OAM ingests GeoTIFF; GDAL reports {driver or 'unknown'}.")
    check("PASS" if crs_ok else "FAIL", "Coordinate reference system",
          "A CRS is declared." if crs_ok else "No CRS is declared. Do not assign one unless the source CRS is known.")
    check("PASS" if width and height and bands else "FAIL", "Raster dimensions and bands",
          f"{width:,} × {height:,}; {len(bands)} band(s)." if width and height and bands else "GDAL did not report valid dimensions and bands.")
    check("PASS" if product in OAM_SUPPORTED_PRODUCTS else "FAIL", "OAM product type",
          f"Preflight evaluated as {product}; OAM may use pixel sampling when auto-detecting some four-band data." if product in OAM_SUPPORTED_PRODUCTS else f"Choose one of: {', '.join(OAM_SUPPORTED_PRODUCTS)}.")

    if product == "visual":
        visual_ok = len(bands) in (3, 4) and bool(types) and all(t in {"BYTE", "UINT8"} for t in types)
        check("PASS" if visual_ok else "FAIL", "Visual pixel contract",
              f"{len(bands)} band(s), types {types}; visual requires 3–4 8-bit bands." if visual_ok else f"Found {len(bands)} band(s), types {types}; declared visual requires 3–4 8-bit bands.")
        if visual_ok and colors[:3] != ["red", "green", "blue"]:
            check("WARN", "Color interpretation", f"GDAL reports {colors}; verify the band order is really RGB before declaring visual.")
        elif visual_ok and len(bands) == 4 and len(colors) > 3 and colors[3] != "alpha":
            check("WARN", "Fourth band", f"Band 4 is {colors[3]}; OAM's metadata step may sample pixels to classify the product, but its JPEG conversion path only treats band 4 as alpha when GDAL explicitly labels it alpha. This may therefore remain a lossless conversion.")
        elif visual_ok:
            check("PASS", "Color interpretation", "Band interpretation is consistent with the declared visual product.")
    elif product in OAM_SUPPORTED_PRODUCTS:
        check("PASS", "Native data preservation", f"{product} products retain their native {types or ['unknown']} data types and band count; no RGB/Byte coercion is applied.")

    decoded = _local_decoded_bytes(info)
    # Match OAM's current validator budget: JPEG visual conversion gets
    # 130 / 0.6 GB; all lossless paths retain the 130 GB default.
    lossy_visual = (
        product == "visual"
        and len(bands) in (3, 4)
        and bool(types)
        and types[0] in {"BYTE", "UINT8"}
        and (len(bands) == 3 or (len(colors) > 3 and colors[3] == "alpha"))
    )
    max_decoded_gb = round(130.0 / 0.45, 1) if lossy_visual else 130.0
    decoded_limit_bytes = max_decoded_gb * 1_000_000_000
    if decoded is None:
        check("WARN", "Decoded size", "Could not estimate decoded size from the reported band types.")
    elif decoded > decoded_limit_bytes:
        check(
            "WARN", "Decoded size",
            f"Estimated decoded size is {decoded / 1e9:.1f} GB; OAM's current default for this conversion path is {max_decoded_gb:g} GB. Deployments may override this.",
        )
    else:
        check(
            "PASS", "Decoded size",
            f"Estimated decoded size is {decoded / 1e9:.2f} GB; OAM's current default for this conversion path is {max_decoded_gb:g} GB (deployment-configurable).",
        )

    if file_size_bytes is None:
        check(
            "WARN", "Source file size",
            "Not verified. Run the generated file-size command; the upstream default is 100 GiB; deployments may override it.",
        )
    else:
        upload_gib = file_size_bytes / 1024**3
        if file_size_bytes > OAM_MAX_UPLOAD_BYTES:
            check(
                "FAIL", "Source file size",
                f"{upload_gib:.2f} GiB exceeds the upstream default 100 GiB uploader ceiling. The deployed service may override this limit; confirm with OAM operators before attempting upload.",
            )
        elif file_size_bytes >= 0.9 * OAM_MAX_UPLOAD_BYTES:
            check(
                "WARN", "Source file size",
                f"{upload_gib:.2f} GiB is within but close to the default 100 GiB uploader ceiling (90%+ used). Leave headroom and confirm the deployed limit.",
            )
        else:
            check(
                "PASS", "Source file size",
                f"{upload_gib:.2f} GiB; below the default 100 GiB OAM uploader ceiling.",
            )

    metadata = (info.get("metadata") or {}).get("IMAGE_STRUCTURE") or {}
    is_cog = str(metadata.get("LAYOUT", "")).upper() == "COG"
    check("PASS" if is_cog else "INFO", "Cloud Optimized GeoTIFF",
          "GDAL reports LAYOUT=COG." if is_cog else "A prebuilt COG is not required: OAM creates its own COG during ingestion.")
    has_overviews = bool(bands) and all(bool(b.get("overviews")) for b in bands)
    check("PASS" if has_overviews else "INFO", "Overviews",
          "Every band reports internal overviews." if has_overviews else "Local overviews are not an upload prerequisite; OAM builds the published COG.")
    transform = info.get("geoTransform")
    transform_ok = has_usable_geotransform(info)
    identity_transform = (
        transform_ok
        and all(abs(float(a) - float(b)) < 1e-12 for a, b in zip(transform, [0, 1, 0, 0, 0, 1]))
    )
    if not transform_ok:
        check("FAIL", "Affine georeferencing",
              "GDAL did not report a usable affine geotransform. A CRS label alone cannot supply pixel locations, GSD, or a footprint; restore the correct georeferencing before upload.")
    elif identity_transform:
        check("WARN", "Affine georeferencing",
              "GDAL reports the identity transform. Confirm the pixel origin and resolution are intentional; OAM derives GSD and footprint from this transform.")
    else:
        check("PASS", "Affine georeferencing", "A finite, non-singular pixel-to-ground transform is present.")

    extent = info.get("wgs84Extent")
    check("PASS" if isinstance(extent, dict) and extent.get("coordinates") else "WARN", "WGS84 extent",
          "GDAL supplied an EPSG:4326 geometry for metadata generation." if isinstance(extent, dict) and extent.get("coordinates") else "GDAL did not supply a WGS84 extent; metadata geometry needs manual investigation.")

    failures = [item for item in checks if item["status"] == "FAIL"]
    warnings = [item for item in checks if item["status"] == "WARN"]
    return {"status": "FAIL" if failures else ("WARN" if warnings else "PASS"), "checks": checks, "decodedBytes": decoded}


# Try importing GDAL for server-side VRT generation; fallback gracefully if unavailable
try:
    from osgeo import gdal
    GDAL_AVAILABLE = True
except ImportError:
    GDAL_AVAILABLE = False

# ---------- Constants ----------
OAM_DEFAULT_LICENSE = ""
HOTOSM_STAC_SEARCH_API = "https://api.imagery.hotosm.org/stac/search"
# Everything that OpenAerialMap shows: uploads, and the images that it takes from
# providers by itself. cop-dem-glo-30 is left out because it has heights, not images.
OAM_COLLECTIONS = (
    "openaerialmap", "maxar-opendata", "noaa-emergency-response", "planet-opendata", "vantor-opendata",
)
OAM_UPLOAD_LOOKUP_API = "https://upload.imagery.hotosm.org/api/v1/uploads/lookup"

STAC_CATALOG_REGISTRY_URL = (
    "https://raw.githubusercontent.com/opengeos/geospatial-data-catalogs/"
    "master/stac_catalogs.json"
)
STAC_SEARCH_MAX_ITEMS = 1000
STAC_SEARCH_MAX_PAGES = 10
IMAGES_PER_PAGE = 12

OAM_FIELDNAMES = [
    "item_url", "title", "platform", "sensor", "date_start", "date_end",
    "image_source_url", "provider", "tags", "license_oam_default", 
    "stac_license_reference", "longitude_risk", "reprojection_command", 
    "provider_item_id", "oam_duplicate_status", "oam_existing_link", "oam_duplicate_note"
]

# ---------- Session State Initialization ----------
if "oam_duplicates" not in st.session_state:
    st.session_state["oam_duplicates"] = {}
if "location_filter_bbox" not in st.session_state:
    st.session_state["location_filter_bbox"] = None
if "pending_drawing" not in st.session_state:
    st.session_state["pending_drawing"] = None
if "last_processed_url" not in st.session_state:
    st.session_state["last_processed_url"] = ""

# ---------- Spatial & Geometry Helpers ----------
def parse_bbox_2d(bbox: list):
    if not bbox or len(bbox) < 4:
        return None
    if len(bbox) >= 6:
        return [bbox[0], bbox[1], bbox[3], bbox[4]]
    return [bbox[0], bbox[1], bbox[2], bbox[3]]

def calculate_exact_iou(stac_geom: dict, oam_bbox: list) -> float:
    if not stac_geom or not oam_bbox:
        return 0.0
    try:
        oam_2d = parse_bbox_2d(oam_bbox)
        if not oam_2d:
            return 0.0
        poly_oam = box(*oam_2d)
        poly_stac = shape(stac_geom)

        if not poly_stac.is_valid:
            poly_stac = poly_stac.buffer(0)
        if not poly_oam.is_valid:
            poly_oam = poly_oam.buffer(0)

        intersection = poly_stac.intersection(poly_oam).area
        union = poly_stac.union(poly_oam).area
        return (intersection / union) if union > 0 else 0.0
    except Exception:
        return 0.0

def extract_event_name_from_url(url: str) -> str:
    match = re.search(r'/events/([^/]+)', url)
    if match:
        return match.group(1)
    
    parsed = urlparse(url)
    path_parts = [p for p in parsed.path.split('/') if p]
    if path_parts:
        last_part = path_parts[-1].replace('.json', '')
        if last_part in ['catalog', 'collection', 'item'] and len(path_parts) > 1:
            return path_parts[-2]
        return last_part
    return "stac_event"

def get_url_event_phase(*urls: str | None) -> str:
    """Return PRE/POST only when a URL path explicitly identifies the event phase."""
    for url in urls:
        if not url:
            continue
        path = urlparse(str(url)).path.casefold()
        if re.search(r"(?:^|/)(?:pre[-_]event|baseline)(?:/|$)", path):
            return "PRE"
        if re.search(r"(?:^|/)post[-_]event(?:/|$)", path):
            return "POST"
    return "OTHER"


def build_oam_phase_title(
    title: str, *, item_url: str | None = None,
    source_url: str | None = None, phase: str | None = None,
) -> str:
    """Add a clear PRE/POST prefix to an OAM title when supported by URL or metadata."""
    url_phase = get_url_event_phase(item_url, source_url)
    resolved_phase = url_phase if url_phase in {"PRE", "POST"} else str(phase or "").strip().upper()
    if resolved_phase not in {"PRE", "POST"}:
        return title
    clean_title = re.sub(r"^\[(?:PRE|POST)\]\s*", "", str(title), flags=re.IGNORECASE)
    return f"[{resolved_phase}] {clean_title}"


def get_item_phase(entry: dict) -> str:
    """The phase in the list. It follows the same order as the upload title, so they never disagree."""
    url_phase = get_url_event_phase(entry.get("item_url"), entry.get("image_source_url"))
    if url_phase != "OTHER":
        return url_phase
    phase = str(entry.get("phase") or "").strip().upper()
    if phase in {"PRE", "POST"}:
        return phase
    # Only the mark in brackets counts. "Preston floods" is a place, not a phase.
    mark = re.search(r"\[(PRE|POST)\]", str(entry.get("title", "")).upper())
    return mark.group(1) if mark else "OTHER"

# ---------- OAM Duplicate Check Helpers ----------
def generate_oam_map_link(oam_id: str, collection: str | None = None) -> str:
    if not oam_id:
        return ""
    return f"https://api.imagery.hotosm.org/map/?href=https://api.imagery.hotosm.org/stac/collections/{collection or 'openaerialmap'}/items/{oam_id}"

def _fetch_oam_duplicate_features(
    params: dict, headers: dict, max_pages: int = 10
) -> tuple[list[dict], int, bool]:
    """Fetch OAM search pages, following only same-endpoint HTTPS GET links.

    Returns (features, pages_checked, incomplete). The ten-page cap bounds
    external requests while making an incomplete search explicit to callers.
    """
    api_parts = urlsplit(HOTOSM_STAC_SEARCH_API)
    current_url = HOTOSM_STAC_SEARCH_API
    current_params = params
    visited: set[str] = set()
    features: list[dict] = []
    page_limit = max(1, min(int(max_pages), 10))

    for page_number in range(1, page_limit + 1):
        parsed_url = urlsplit(current_url)
        if (
            parsed_url.scheme != "https"
            or parsed_url.netloc.lower() != api_parts.netloc.lower()
            or parsed_url.path.rstrip("/") != api_parts.path.rstrip("/")
        ):
            raise ValueError("OAM pagination link left the trusted items endpoint.")
        if current_url in visited:
            raise ValueError("OAM pagination returned a repeated next link.")
        visited.add(current_url)

        response = requests.get(
            current_url,
            params=current_params,
            headers=headers,
            timeout=10,
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise ValueError(f"OAM API returned HTTP {response.status_code}.")
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("OAM API returned an invalid page.")
        page_features = payload.get("features", [])
        if not isinstance(page_features, list):
            raise ValueError("OAM API returned an invalid features list.")
        remaining_items = 1000 - len(features)
        features.extend(
            item for item in page_features[:remaining_items] if isinstance(item, dict)
        )
        if len(page_features) > remaining_items:
            return features, page_number, True

        links = payload.get("links") or []
        if not isinstance(links, list):
            raise ValueError("OAM API returned invalid pagination links.")
        next_link = next(
            (
                link for link in links
                if isinstance(link, dict) and link.get("rel") == "next"
            ),
            None,
        )
        if not next_link:
            return features, page_number, False
        if len(features) >= 1000:
            return features, page_number, True

        method = str(next_link.get("method") or "GET").upper()
        if method != "GET":
            raise ValueError("OAM pagination advertised an unsupported non-GET link.")
        href = next_link.get("href")
        if not isinstance(href, str) or not href.strip():
            raise ValueError("OAM pagination advertised an empty next link.")
        next_url = urljoin(current_url, href.strip())
        next_parts = urlsplit(next_url)
        if (
            next_parts.scheme != "https"
            or next_parts.netloc.lower() != api_parts.netloc.lower()
            or next_parts.path.rstrip("/") != api_parts.path.rstrip("/")
        ):
            raise ValueError("OAM pagination link left the trusted items endpoint.")

        if page_number == page_limit:
            return features, page_number, True
        current_url = next_url
        current_params = None

    return features, page_limit, False


def parse_utc_day(value: Any) -> date | None:
    """Return the UTC calendar day of an ISO 8601 timestamp, or None."""
    text = re.sub(r"(\.\d{6})\d+", r"\1", str(value or "").strip())
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is not None:
        parsed = parsed.astimezone(timezone.utc)
    return parsed.date()


def compare_capture_day(scene_datetime: Any, oam_properties: dict) -> tuple[str, str]:
    """Compare capture days, returning (SAME | DIFFERENT | UNKNOWN, OAM date label).

    OAM items may carry only a day (midnight UTC), so times are not compared.
    STAC allows a start/end range instead of a single datetime.
    """
    single = oam_properties.get("datetime")
    start = parse_utc_day(oam_properties.get("start_datetime") or single)
    end = parse_utc_day(oam_properties.get("end_datetime") or single)
    start, end = start or end, end or start
    scene = parse_utc_day(scene_datetime)
    if start is None or end is None or scene is None:
        return "UNKNOWN", ""
    label = start.isoformat() if start == end else f"{start.isoformat()} to {end.isoformat()}"
    return ("SAME" if start <= scene <= end else "DIFFERENT"), label


def check_oam_duplicate(meta: dict) -> dict:
    provider_item_id = str(meta.get("provider_item_id") or "").strip()
    stac_bbox = parse_bbox_2d(meta.get("bbox"))
    stac_geom = meta.get("geometry")
    if not stac_geom and stac_bbox:
        west, south, east, north = stac_bbox
        stac_geom = {
            "type": "Polygon",
            "coordinates": [[
                [west, south], [east, south], [east, north], [west, north], [west, south],
            ]],
        }
    headers = {"User-Agent": "STAC-to-OAM-Tool/8.1"}

    if not stac_bbox:
        return {
            "exists": False,
            "oam_id": None,
            "status_str": "Unable to check: missing or invalid imagery bounding box",
            "link": "",
            "error": "Missing or invalid imagery bounding box",
            "pages_checked": 0,
        }

    try:
        # OAM's public lookup resolves successful uploads from their original
        # external_id. Its 404 intentionally hides both unknown and unpublished
        # uploads, so only a 200 response can confirm a successful upload here.
        if provider_item_id:
            lookup_response = requests.get(
                OAM_UPLOAD_LOOKUP_API,
                params={"external_id": provider_item_id},
                headers=headers,
                timeout=10,
                allow_redirects=False,
            )
            if lookup_response.status_code == 200:
                lookup = lookup_response.json()
                if (
                    not isinstance(lookup, dict)
                    or lookup.get("external_id") != provider_item_id
                    or lookup.get("status") != "Succeeded"
                    or not isinstance(lookup.get("item_id"), str)
                    or not lookup["item_id"].strip()
                ):
                    raise ValueError(
                        "OAM upload lookup returned an invalid published-upload response."
                    )
                oam_id = lookup["item_id"].strip()
                return {
                    "exists": True,
                    "oam_id": oam_id,
                    "status_str": "Already exists (External ID match)",
                    "link": generate_oam_map_link(oam_id),
                    "error": None,
                    "pages_checked": 0,
                }
            if lookup_response.status_code != 404:
                raise ValueError(
                    f"OAM upload lookup returned HTTP {lookup_response.status_code}."
                )

        bbox_str = ",".join(str(v) for v in stac_bbox)
        params = {"collections": ",".join(OAM_COLLECTIONS), "bbox": bbox_str, "limit": 100}
        features, pages_checked, incomplete = _fetch_oam_duplicate_features(
            params, headers
        )
        # An exact match wins, so look for one in all results before comparing areas.
        for item in features:
            stac_id = str(item.get("id") or "")
            properties = item.get("properties") or {}
            external_id = str(properties.get("oam:external_id") or "").strip()

            # OAM's STAC extension stores the original source identifier here;
            # the STAC Item ID is a separate OAM-generated upload identifier.
            if provider_item_id and external_id == provider_item_id:
                return {
                    "exists": True,
                    "oam_id": stac_id or None,
                    "status_str": "Already exists (External ID match)",
                    "link": generate_oam_map_link(stac_id, item.get("collection")),
                    "error": None,
                    "pages_checked": pages_checked,
                }

            # Images that OpenAerialMap takes from a provider keep the provider's
            # ID. Planet's merged mosaics get a new one, but link to their source.
            source_match = bool(meta.get("item_url")) and any(
                isinstance(link, dict) and link.get("rel") == "derived_from"
                and link.get("href") == meta["item_url"]
                for link in item.get("links") or []
            )
            if source_match or (provider_item_id and stac_id == provider_item_id):
                return {
                    "exists": True,
                    "oam_id": stac_id,
                    "status_str": "Already exists (Exact ID match)",
                    "link": generate_oam_map_link(stac_id, item.get("collection")),
                    "error": None,
                    "pages_checked": pages_checked,
                }

        other_date: dict | None = None
        for item in features:
            stac_id = str(item.get("id") or "")
            properties = item.get("properties") or {}
            oam_bbox = item.get("bbox")
            if oam_bbox:
                iou = calculate_exact_iou(stac_geom, oam_bbox)
                if iou > 0.70:
                    day_match, oam_day = compare_capture_day(
                        meta.get("raw_datetime"), properties
                    )
                    if day_match == "DIFFERENT":
                        # Same place on another day is not a duplicate. Keep the
                        # closest footprint for a note and keep looking.
                        if other_date is None or iou > other_date["iou"]:
                            other_date = {"iou": iou, "day": oam_day, "id": stac_id, "collection": item.get("collection")}
                        continue
                    date_note = (
                        "same date" if day_match == "SAME"
                        else "capture date unknown, check manually"
                    )
                    return {
                        "exists": True,
                        "oam_id": stac_id,
                        "status_str": (
                            f"Already exists (Spatial Overlap {int(iou * 100)}%, {date_note})"
                        ),
                        "link": generate_oam_map_link(stac_id, item.get("collection")),
                        "error": None,
                        "pages_checked": pages_checked,
                    }

        other_date_note = (
            f"Same area, different date ({other_date['day']})" if other_date else ""
        )
        related_link = generate_oam_map_link(other_date["id"], other_date["collection"]) if other_date else ""

        if incomplete:
            return {
                "exists": False,
                "oam_id": None,
                "status_str": (
                    f"Inconclusive: OAM search reached the {pages_checked}-page "
                    "safety limit; additional results may exist"
                ),
                "link": "",
                "error": None,
                "pages_checked": pages_checked,
                "note": other_date_note,
                "related_link": related_link,
            }

        return {
            "exists": False,
            "oam_id": None,
            "status_str": (
                "Not found in published OAM catalogue "
                "(unpublished uploads are not visible to public lookup)"
            ),
            "link": "",
            "error": None,
            "pages_checked": pages_checked,
            "note": other_date_note,
            "related_link": related_link,
        }
    except Exception as e:
        return {
            "exists": False,
            "oam_id": None,
            "status_str": f"Check Failed: {e}",
            "link": "",
            "error": str(e),
            "pages_checked": 0,
        }



# ---------- Public STAC discovery and API search ----------
def parse_stac_catalog_registry(records: Any) -> list[dict[str, Any]]:
    """Keep public, HTTPS STAC catalog records from the OpenGeo registry."""
    if not isinstance(records, list):
        raise ValueError("The STAC catalog registry must contain a JSON list.")
    public_records = []
    for record in records:
        if not isinstance(record, dict):
            continue
        if record.get("access") != "public" or record.get("isPrivate") is not False:
            continue
        title = str(record.get("title") or "").strip()
        url = str(record.get("url") or "").strip()
        try:
            parsed = urlsplit(url)
        except ValueError:
            continue
        if not title or parsed.scheme != "https" or not parsed.netloc:
            continue
        public_records.append({
            "title": title,
            "url": url,
            "summary": str(record.get("summary") or "").strip(),
            "updated": str(record.get("updated") or "").strip(),
            "is_api": bool(record.get("isApi")),
            "slug": str(record.get("slug") or "").strip(),
        })
    return sorted(public_records, key=lambda item: item["title"].casefold())


def filter_public_stac_catalogs(
    catalogs: list[dict[str, Any]], query: str = ""
) -> list[dict[str, Any]]:
    """Filter catalog titles and summaries without changing the source records."""
    term = str(query or "").strip().casefold()
    if not term:
        return list(catalogs)
    return [
        catalog for catalog in catalogs
        if term in catalog.get("title", "").casefold()
        or term in catalog.get("summary", "").casefold()
    ]


@st.cache_data(ttl=3600, show_spinner=False)
def load_public_stac_catalogs() -> list[dict[str, Any]]:
    """Load the public catalog directory on demand; do not block normal browsing."""
    response = requests.get(STAC_CATALOG_REGISTRY_URL, timeout=20)
    response.raise_for_status()
    return parse_stac_catalog_registry(response.json())


@st.cache_data(ttl=600, show_spinner=False)
def fetch_stac_api_root(root_url: str) -> dict[str, Any]:
    """Fetch a STAC API root document for search-link discovery."""
    response = requests.get(root_url, timeout=15)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("links"), list):
        raise ValueError("The URL did not return a STAC root document with links.")
    return payload


def find_stac_search_endpoint(root_url: str, root_data: dict[str, Any]) -> str:
    """Resolve an advertised GET /search link; never guess an endpoint path."""
    for link in root_data.get("links", []):
        if not isinstance(link, dict) or link.get("rel") != "search":
            continue
        if str(link.get("method") or "GET").upper() != "GET":
            continue
        href = str(link.get("href") or "").strip()
        if not href:
            continue
        try:
            endpoint = urljoin(root_url, href)
            parsed = urlsplit(endpoint)
        except ValueError:
            continue
        if parsed.scheme == "https" and parsed.netloc:
            return endpoint
    raise ValueError(
        "This STAC root does not advertise an HTTPS GET search link. "
        "Use catalog browsing or another STAC API endpoint; POST-only search is not supported here."
    )


def build_stac_search_url(
    search_url: str,
    bbox: str = "",
    datetime_range: str = "",
    collections: str = "",
    limit: int = 100,
) -> str:
    """Build a STAC Item Search GET URL from validated core search parameters."""
    try:
        parsed = urlsplit(str(search_url or "").strip())
    except ValueError as exc:
        raise ValueError("The STAC search endpoint must be a valid HTTPS URL.") from exc
    if parsed.scheme != "https" or not parsed.netloc:
        raise ValueError("The STAC search endpoint must be an HTTPS URL.")
    try:
        result_limit = int(limit)
    except (TypeError, ValueError) as exc:
        raise ValueError("Search limit must be a whole number from 1 to 1000.") from exc
    if not 1 <= result_limit <= 1000:
        raise ValueError("Search limit must be a whole number from 1 to 1000.")

    params = dict(parse_qsl(parsed.query, keep_blank_values=True))
    bbox_value = str(bbox or "").strip()
    if bbox_value:
        try:
            coordinates = [float(value.strip()) for value in bbox_value.split(",")]
        except ValueError as exc:
            raise ValueError("BBox must contain four comma-separated numbers: west,south,east,north.") from exc
        if len(coordinates) != 4 or not all(math.isfinite(value) for value in coordinates):
            raise ValueError("BBox must contain four finite numbers: west,south,east,north.")
        west, south, east, north = coordinates
        if not (-180 <= west <= 180 and -180 <= east <= 180 and -90 <= south <= 90 and -90 <= north <= 90):
            raise ValueError("BBox coordinates must use WGS84 longitude/latitude ranges.")
        if west == east or south >= north:
            raise ValueError("BBox must have non-zero width and height; south must be less than north.")
        params["bbox"] = ",".join(value.strip() for value in bbox_value.split(","))

    datetime_value = str(datetime_range or "").strip()
    if datetime_value:
        params["datetime"] = datetime_value

    collection_values = [value.strip() for value in str(collections or "").split(",") if value.strip()]
    if collection_values:
        params["collections"] = ",".join(collection_values)

    params["limit"] = str(result_limit)
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(params), ""))


def find_stac_thumbnail_url(item_data: dict[str, Any], item_url: str) -> str | None:
    """Return an advertised HTTPS raster-independent thumbnail image, if present."""
    assets = item_data.get("assets") or {}
    if not isinstance(assets, dict):
        return None
    for key, asset in assets.items():
        if not isinstance(asset, dict):
            continue
        roles = [str(role).casefold() for role in (asset.get("roles") or [])]
        asset_key = str(key).casefold()
        media_type = str(asset.get("type") or "").split(";", 1)[0].casefold()
        href = str(asset.get("href") or "").strip()
        is_thumbnail = "thumbnail" in roles or "thumbnail" in asset_key
        if not is_thumbnail or not href:
            continue
        try:
            is_image = media_type.startswith("image/") or urlsplit(href).path.casefold().endswith(
                (".jpg", ".jpeg", ".png", ".webp")
            )
            if not is_image:
                continue
            absolute_url = resolve_relative_url(item_url, href)
            parsed = urlsplit(absolute_url)
        except ValueError:
            continue
        if parsed.scheme == "https" and parsed.netloc:
            return absolute_url
    return None

# ---------- STAC Crawling & Metadata Parsing ----------
def extract_real_stac_url(browser_url: str) -> str:
    if "#/external/" in browser_url:
        raw_url = browser_url.split("#/external/")[-1].strip()
    elif "/external/" in browser_url:
        raw_url = browser_url.split("/external/")[-1].strip()
    else:
        raw_url = browser_url.strip()
    real_url = raw_url
    if "/external/" in browser_url:
        # What comes after ? belongs to the STAC Browser page, not to the catalog.
        real_url = unquote(raw_url).split("?")[0]
    parsed = urlparse(real_url)
    if not parsed.scheme:
        real_url = "https://" + real_url
    return real_url


def build_editor_tile_urls(tile_url_template: str) -> tuple[str, str]:
    """Validate a public XYZ/TMS template and return iD/Tasking Manager and JOSM URLs.

    The source must already expose a tile service. A STAC Item or COG URL alone
    is not a tile template and cannot be converted into tiles by this app.
    """
    template = (tile_url_template or "").strip()
    try:
        parts = urlsplit(template)
        hostname = parts.hostname
    except ValueError as exc:
        raise ValueError("Enter a valid HTTPS tile URL template.") from exc

    if parts.scheme.lower() != "https" or not hostname or parts.username or parts.password:
        raise ValueError("The tile URL must be an absolute public HTTPS URL.")

    placeholders = re.findall(r"\{([^{}]+)\}", template)
    if placeholders.count("x") != 1 or placeholders.count("y") != 1:
        raise ValueError("The template must contain exactly one {x} and one {y} placeholder.")
    if placeholders.count("z") + placeholders.count("zoom") != 1:
        raise ValueError("The template must contain exactly one {z} or {zoom} placeholder.")
    if any(name not in {"x", "y", "z", "zoom"} for name in placeholders):
        raise ValueError("Only {z}/{zoom}, {x}, and {y} placeholders are supported.")
    if " " in template:
        raise ValueError("The tile URL template cannot contain spaces.")

    tasking_manager_url = template.replace("{zoom}", "{z}")
    josm_url = "tms:" + template.replace("{z}", "{zoom}")
    return tasking_manager_url, josm_url


def normalize_planet_disaster_browser_url(url: str) -> str:
    """Convert Source Cooperative event browser pages into their STAC catalog URLs."""
    try:
        parsed = urlsplit(str(url or "").strip())
    except ValueError:
        return str(url or "").strip()
    if parsed.scheme != "https" or parsed.netloc.casefold() not in {"source.coop", "www.source.coop"}:
        return str(url or "").strip()
    path = parsed.path.rstrip("/")
    if path == "/planet/disasterdata":
        return PLANET_DISASTER_CATALOG_URL
    # Source Cooperative browser links can be pasted either as the event page
    # or as its explicit /catalog.json document. Both must resolve to the
    # data.source.coop STAC endpoint used by the catalog crawler.
    match = re.fullmatch(
        r"/planet/disasterdata/([a-z0-9][a-z0-9-]*)(?:/catalog\.json)?",
        path,
        re.IGNORECASE,
    )
    if match:
        return f"https://data.source.coop/planet/disasterdata/{match.group(1)}/catalog.json"
    return str(url or "").strip()

def resolve_relative_url(base_url: str, relative_url: str) -> str:
    if relative_url.startswith(('http://', 'https://')):
        return relative_url
    elif relative_url.startswith('./'):
        relative_url = relative_url[2:]
    return urljoin(base_url, relative_url)

def format_datetime_display(iso_str: str) -> str:
    if not iso_str:
        return ""
    try:
        s = iso_str.strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        s = re.sub(r"(\.\d{6})\d+", r"\1", s)
        dt = datetime.fromisoformat(s)
        return dt.strftime("%b %d, %Y %I:%M %p")
    except Exception:
        return iso_str

def guess_provider_name(item_data: dict, item_url: str, inherited_context: dict | None = None) -> str:
    properties = item_data.get("properties", {})
    context = inherited_context or {}
    if is_vantor_open_data_catalog_url(item_url):
        return VANTOR_OPEN_DATA_PROVIDER
    providers = properties.get("providers") or item_data.get("providers") or context.get("providers") or []
    if providers and isinstance(providers, list):
        p_name = providers[0].get("name")
        if p_name:
            return p_name
    parsed = urlparse(item_url)
    domain = parsed.netloc.lower()
    if "vantor" in domain:
        return "Vantor"
    if "maxar" in domain:
        return "Maxar"
    if is_planet_disaster_catalog_url(item_url):
        return PLANET_DISASTER_PROVIDER
    return domain or "Unknown"


def extract_oam_metadata(
    item_url: str, item_data: dict, tiff_url: str,
    inherited_context: dict | None = None,
) -> dict:
    properties = item_data.get("properties", {})
    context = merge_stac_metadata_context(item_data, inherited_context)
    title = properties.get("title") or item_data.get("id", "")
    instruments = properties.get("instruments") or context.get("instruments") or []
    constellation = properties.get("constellation") or context.get("constellation") or ""
    vehicle_name = properties.get("vehicle_name") or context.get("vehicle_name") or ""
    if instruments:
        sensor = ", ".join(instruments) if isinstance(instruments, list) else str(instruments)
    elif constellation and vehicle_name:
        sensor = f"{str(constellation).title()} {vehicle_name}"
    else:
        sensor = str(constellation).title() or str(vehicle_name) or "Satellite Sensor"

    raw_dt = properties.get("datetime", "")
    dt_display = format_datetime_display(raw_dt)
    stac_license = item_data.get("license") or properties.get("license") or context.get("license")
    if not stac_license and is_planet_disaster_catalog_url(item_url):
        stac_license = PLANET_DISASTER_LICENSE
    elif not stac_license and is_vantor_open_data_catalog_url(item_url):
        stac_license = VANTOR_OPEN_DATA_LICENSE

    return {
        "item_url": item_url,
        "title": title,
        "platform": "Satellite",
        "sensor": sensor,
        "date_start": dt_display,
        "date_end": dt_display,
        "raw_datetime": raw_dt,
        "phase": context.get("phase") or properties.get("phase") or properties.get("odp:phase") or "",
        "provider": guess_provider_name(item_data, item_url, context),
        "tags": "",
        "license_oam_default": stac_license or "",
        "stac_license_reference": stac_license or "",
        "image_source_url": tiff_url or "",
        "thumbnail_url": find_stac_thumbnail_url(item_data, item_url),
        "cloud_cover": properties.get("eo:cloud_cover"),
        "longitude_risk": False,
        "reprojection_command": "",
        "bbox": item_data.get("bbox"),
        "geometry": item_data.get("geometry"),
        "provider_item_id": item_data.get("id", ""),
        "oam_duplicate_status": "Not checked",
        "oam_existing_link": ""
    }


def bbox_intersects(item_bbox, filter_bbox) -> bool:
    parsed_item = parse_bbox_2d(item_bbox)
    if not parsed_item or not filter_bbox:
        return True
    iw, is_, ie, in_ = parsed_item
    fw, fs, fe, fn = filter_bbox
    return not (ie < fw or iw > fe or in_ < fs or is_ > fn)

def fetch_json(
    url: str,
    failures: list[dict] | None = None,
    max_attempts: int = 2,
    timeout: tuple[int, int] = (5, 20),
):
    """Fetch STAC JSON with bounded retries for transient network/server failures.

    The connect/read timeout tuple avoids treating a slow public object store as
    an immediate failure. Callers may collect exhausted failures for a summary
    instead of emitting one Streamlit warning per scene.
    """
    retryable_statuses = {429, 500, 502, 503, 504}
    last_error = None
    attempts = max(1, int(max_attempts))

    for attempt in range(attempts):
        response = None
        try:
            response = requests.get(url, timeout=timeout)
            response.raise_for_status()
            return response.json()
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as exc:
            last_error = exc
        except requests.exceptions.HTTPError as exc:
            last_error = exc
            status = response.status_code if response is not None else None
            if status not in retryable_statuses:
                break
        except Exception as exc:
            last_error = exc
            break

        if attempt + 1 < attempts:
            time.sleep(min(1.5 * (2 ** attempt), 4.0))

    failure = {
        "url": url,
        "error": str(last_error or "Unknown request failure"),
        "attempts": attempts,
    }
    if failures is not None:
        failures.append(failure)
    else:
        st.warning(
            f"Failed to fetch {url} after {attempts} attempts: "
            f"{failure['error']}"
        )
    return None

def generate_tiff_url_from_stac(
    stac_item_url: str, item_data: dict, inherited_context: dict | None = None
) -> tuple[str | None, bool]:
    assets = item_data.get("assets", {})
    if not isinstance(assets, dict) or not assets:
        return None, False

    is_planet = is_planet_disaster_catalog_url(stac_item_url)
    provider_names = [
        str(provider.get("name", "")).casefold()
        for provider in (inherited_context or {}).get("providers", [])
        if isinstance(provider, dict)
    ]
    is_planet = is_planet or any("planet" in name for name in provider_names)

    for key, asset in assets.items():
        if not isinstance(asset, dict):
            continue
        href = str(asset.get("href") or "").strip()
        roles = [str(role).casefold() for role in (asset.get("roles") or [])]
        asset_key = str(key).casefold()
        asset_type = str(asset.get("type") or "").casefold()
        asset_path = urlsplit(href).path.casefold() if href else ""
        is_mask = "mask" in asset_key or asset_key in {"udm", "udm2"} or any("mask" in role for role in roles)
        is_visual = "visual" in roles or asset_key in {"visual", "rgb", "overview"} or "rgb" in asset_key
        is_tiff = asset_path.endswith((".tif", ".tiff")) or "geotiff" in asset_type
        # OpenAerialMap fetches the file from the web, so an s3:// address is no use.
        is_web = urlsplit(resolve_relative_url(stac_item_url, href)).scheme in {"http", "https"}
        if href and is_visual and is_tiff and is_web and not is_mask:
            return resolve_relative_url(stac_item_url, href), False

    if is_planet:
        return None, False

    for key, asset in assets.items():
        if not isinstance(asset, dict):
            continue
        href = str(asset.get("href") or "").strip()
        roles = [str(role).casefold() for role in (asset.get("roles") or [])]
        asset_key = str(key).casefold()
        asset_type = str(asset.get("type") or "").casefold()
        asset_path = urlsplit(href).path.casefold() if href else ""
        is_mask = "mask" in asset_key or asset_key in {"udm", "udm2"} or any("mask" in role for role in roles)
        is_tiff = asset_path.endswith((".tif", ".tiff")) or "geotiff" in asset_type
        is_web = urlsplit(resolve_relative_url(stac_item_url, href)).scheme in {"http", "https"}
        if href and is_tiff and is_web and not is_mask:
            return resolve_relative_url(stac_item_url, href), False
    return None, False


def process_item_data(
    item_url: str, item_data: dict, tiff_links: list, oam_items: list,
    inherited_context: dict | None = None,
):
    tiff_url, is_guessed = generate_tiff_url_from_stac(item_url, item_data, inherited_context)
    meta = extract_oam_metadata(item_url, item_data, tiff_url, inherited_context)
    if tiff_url:
        tiff_links.append({
            "item_url": item_url,
            "tiff_url": tiff_url,
            "provider_item_id": meta["provider_item_id"],
            "provider": meta["provider"],
            "guessed": is_guessed,
            "title": meta["title"],
            "phase": meta["phase"],
            "raw_datetime": meta["raw_datetime"]
        })
    oam_items.append(meta)


def is_planet_disaster_catalog_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or "").strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.netloc.casefold() == "data.source.coop" and parsed.path.startswith("/planet/disasterdata/")


def build_hot_mosaic_tile_urls(
    collection_id: str, items: list[dict], *, nodata: str | None = None,
    tile_host: str = "api.imagery.hotosm.org",
) -> tuple[str, str]:
    """Build HOT TiTiler mosaic URLs for selected STAC items."""
    if not re.fullmatch(r"[a-z0-9-]+", str(collection_id or "")):
        raise ValueError("A valid HOT STAC collection ID is required.")

    ids = [
        str(item.get("provider_item_id") or "").strip()
        for item in items
        if str(item.get("provider_item_id") or "").strip()
    ]
    if not ids:
        raise ValueError("Could not extract STAC Item IDs for these scenes.")

    ids_str = ",".join(quote(item_id, safe="") for item_id in ids)
    query = f"ids={ids_str}&assets=visual"
    if nodata is not None:
        query += f"&nodata={quote(str(nodata), safe='')}"

    if tile_host not in {"api.imagery.hotosm.org", "tiles.imagery.hotosm.org"}:
        raise ValueError("A supported HOT imagery tile hostname is required.")
    base = f"https://{tile_host}/raster/collections/{collection_id}/tiles/WebMercatorQuad"
    return (
        f"{base}/{{z}}/{{x}}/{{y}}?{query}",
        f"tms:{base}/{{zoom}}/{{x}}/{{y}}?{query}",
    )


@st.cache_data(show_spinner=False, ttl=600)
def find_hot_collection_item_ids(
    collection_id: str, item_ids: tuple[str, ...], *, timeout: int = 20, batch_size: int = 40
) -> set[str]:
    """Return selected IDs actually indexed in HOT STAC for this collection.

    HOT TiTiler's collection and item routes read from HOT's PgSTAC catalogue;
    a matching Source Cooperative item ID alone is not sufficient.
    """
    if not re.fullmatch(r"[a-z0-9-]+", str(collection_id or "")):
        raise ValueError("A valid HOT STAC collection ID is required.")
    ids = list(dict.fromkeys(item_ids))
    if batch_size < 1:
        raise ValueError("The HOT STAC search batch size must be positive.")

    found: set[str] = set()
    for start in range(0, len(ids), batch_size):
        batch = ids[start:start + batch_size]
        response = requests.get(
            "https://api.imagery.hotosm.org/stac/search",
            params={
                "collections": collection_id,
                "ids": ",".join(batch),
                "limit": len(batch),
            },
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
        features = payload.get("features", []) if isinstance(payload, dict) else []
        found.update(
            str(feature.get("id"))
            for feature in features
            if isinstance(feature, dict) and feature.get("id")
        )
    return found


def is_long_tile_url(url: str, threshold: int = TILE_URL_WARNING_THRESHOLD) -> bool:
    """Flag potentially fragile long URLs; threshold is advisory, not a HOT limit."""
    return len(str(url or "")) >= threshold


def is_planet_disaster_root_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or "").strip())
    except ValueError:
        return False
    return parsed.scheme == "https" and parsed.netloc.casefold() == "data.source.coop" and parsed.path.rstrip("/") == "/planet/disasterdata/catalog.json"


def is_vantor_open_data_catalog_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or "").strip())
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.netloc.casefold() == "vantor-opendata.s3.amazonaws.com"
        and parsed.path.startswith("/events/")
    )


def is_vantor_open_data_root_url(url: str) -> bool:
    try:
        parsed = urlsplit(str(url or "").strip())
    except ValueError:
        return False
    return (
        parsed.scheme == "https"
        and parsed.netloc.casefold() == "vantor-opendata.s3.amazonaws.com"
        and parsed.path.rstrip("/") == "/events/catalog.json"
    )


def parse_vantor_open_data_events(root_url: str, root_data: dict) -> list[dict]:
    """Return same-origin Vantor event catalogs/collections advertised by the root."""
    if not is_vantor_open_data_root_url(root_url) or not isinstance(root_data, dict):
        return []
    events, seen = [], set()
    for link in root_data.get("links", []):
        if not isinstance(link, dict) or link.get("rel") not in {"child", "collection"}:
            continue
        href = str(link.get("href") or "").strip()
        if not href:
            continue
        try:
            absolute_url = urljoin(root_url, href)
            parsed = urlsplit(absolute_url)
        except ValueError:
            continue
        path_parts = [part for part in parsed.path.split("/") if part]
        if (
            parsed.scheme != "https"
            or parsed.netloc.casefold() != "vantor-opendata.s3.amazonaws.com"
            or len(path_parts) < 3
            or path_parts[0] != "events"
            or not path_parts[-1].lower().endswith(".json")
            or absolute_url in seen
        ):
            continue
        seen.add(absolute_url)
        slug = path_parts[-2] if len(path_parts) > 2 else path_parts[-1]
        events.append({
            # Vantor slugs already carry their own capitals ("DRC-Ebola-May-2026").
            "title": str(
                link.get("title")
                or (slug.title() if slug.islower() else slug).replace("-", " ")
            ),
            "summary": str(link.get("description") or link.get("title") or ""),
            "url": absolute_url,
        })
    return events


@st.cache_data(show_spinner=False, ttl=600)
def load_vantor_open_data_events(root_url: str) -> list[dict]:
    """Cache the Vantor root catalog; selected events are crawled separately."""
    root_data = fetch_json(root_url)
    return parse_vantor_open_data_events(root_url, root_data or {})


def parse_planet_disaster_events(root_url: str, root_data: dict) -> list[dict]:
    """Return same-origin event catalog links advertised by the Planet root."""
    if not is_planet_disaster_root_url(root_url) or not isinstance(root_data, dict):
        return []
    events, seen = [], set()
    for link in root_data.get("links", []):
        if not isinstance(link, dict) or link.get("rel") != "child":
            continue
        href = str(link.get("href") or "").strip()
        if not href:
            continue
        try:
            absolute_url = urljoin(root_url, href)
            parsed = urlsplit(absolute_url)
        except ValueError:
            continue
        path_parts = [part for part in parsed.path.split("/") if part]
        if (
            parsed.scheme != "https" or parsed.netloc.casefold() != "data.source.coop"
            or len(path_parts) != 4 or path_parts[:2] != ["planet", "disasterdata"]
            or path_parts[-1] != "catalog.json" or absolute_url in seen
        ):
            continue
        seen.add(absolute_url)
        slug = path_parts[-2]
        events.append({
            "title": str(link.get("title") or slug.replace("-", " ").title()),
            "summary": str(link.get("description") or link.get("title") or ""),
            "url": absolute_url,
        })
    return events


def parse_planet_disaster_directory_events(directory_url: str, directory_html: str) -> list[dict]:
    """Return direct event folders from the public Source Cooperative directory listing."""
    from html.parser import HTMLParser

    try:
        directory = urlsplit(directory_url)
    except ValueError:
        return []
    if (
        directory.scheme != "https"
        or directory.netloc.casefold() not in {"source.coop", "www.source.coop"}
        or directory.path.rstrip("/") != "/planet/disasterdata"
    ):
        return []

    class DirectoryLinkParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.events = []
            self.seen = set()

        def handle_starttag(self, tag, attrs):
            if tag.lower() != "a":
                return
            href = dict(attrs).get("href")
            if not href:
                return
            try:
                parsed = urlsplit(urljoin(directory_url, href))
            except ValueError:
                return
            match = re.fullmatch(
                r"/planet/disasterdata/([a-z0-9][a-z0-9-]*)/?",
                parsed.path,
                re.IGNORECASE,
            )
            if (
                parsed.scheme != "https"
                or parsed.netloc.casefold() not in {"source.coop", "www.source.coop"}
                or not match
            ):
                return
            slug = match.group(1)
            catalog_url = f"https://data.source.coop/planet/disasterdata/{slug}/catalog.json"
            if catalog_url in self.seen:
                return
            self.seen.add(catalog_url)
            self.events.append({
                "title": slug.replace("-", " ").title(),
                "summary": "",
                "url": catalog_url,
            })

    parser = DirectoryLinkParser()
    parser.feed(str(directory_html or ""))
    return parser.events


def merge_planet_disaster_events(root_events: list[dict], supplemental_events: list[dict]) -> list[dict]:
    """Keep root-catalog order and prepend unique, date-ordered directory additions."""
    existing = {
        str(event.get("url") or "")
        for event in root_events
        if isinstance(event, dict)
    }
    additions = [
        event for event in supplemental_events
        if isinstance(event, dict)
        and event.get("url")
        and event["url"] not in existing
    ]

    def event_date(event):
        match = re.search(r"20\d{2}-\d{2}-\d{2}", str(event.get("url") or ""))
        return match.group(0) if match else ""

    additions.sort(key=event_date, reverse=True)
    return additions + list(root_events)


@st.cache_data(show_spinner=False, ttl=600)
def load_planet_disaster_events(root_url: str) -> list[dict]:
    """Load STAC child links and supplement events omitted from the root catalog."""
    root_data = fetch_json(root_url)
    root_events = parse_planet_disaster_events(root_url, root_data or {})
    try:
        response = requests.get(
            "https://source.coop/planet/disasterdata/",
            timeout=(5, 15),
        )
        response.raise_for_status()
        directory_events = parse_planet_disaster_directory_events(
            "https://source.coop/planet/disasterdata/",
            response.text,
        )
        existing_urls = {event["url"] for event in root_events}
        supplemental_events = []
        for event in directory_events:
            if event["url"] in existing_urls:
                continue
            catalog_data = fetch_json(event["url"], max_attempts=1, timeout=(5, 10))
            if not isinstance(catalog_data, dict) or catalog_data.get("type") != "Catalog":
                continue
            event["title"] = str(catalog_data.get("title") or event["title"])
            event["summary"] = str(catalog_data.get("description") or "")
            supplemental_events.append(event)
        return merge_planet_disaster_events(root_events, supplemental_events)
    except requests.RequestException:
        # Keep the STAC root usable if the browser directory is temporarily unavailable.
        return root_events


def merge_stac_metadata_context(document: dict, inherited_context: dict | None = None) -> dict:
    """Inherit source metadata while letting each STAC node define its own phase."""
    context = dict(inherited_context or {})
    if not isinstance(document, dict):
        return context
    properties = document.get("properties") or {}
    for key in ("license", "providers", "platform", "instruments", "constellation", "vehicle_name", "phase", "odp:phase"):
        value = document.get(key)
        if value in (None, "", []):
            value = properties.get(key)
        if value not in (None, "", []):
            context[key] = value

    # A child catalog's phase is more specific than its parent's phase. Do not
    # infer a phase from a root description that mentions both phases.
    explicit_phase = document.get("phase") or document.get("odp:phase")
    if explicit_phase in (None, "", []):
        explicit_phase = properties.get("phase") or properties.get("odp:phase")
    if explicit_phase not in (None, "", []):
        phase_text = str(explicit_phase).strip().upper()
        if phase_text in {"PRE", "PRE-EVENT", "PRE_EVENT"}:
            context["phase"] = "PRE"
        elif phase_text in {"POST", "POST-EVENT", "POST_EVENT"}:
            context["phase"] = "POST"
        else:
            context["phase"] = explicit_phase
    else:
        description = " ".join(
            str(value or "") for value in (
                document.get("id"), document.get("title"),
                document.get("description"), properties.get("title"),
            )
        ).casefold()
        is_pre = bool(re.search(r"\b(pre[- ]event|baseline)\b", description))
        is_post = bool(re.search(r"\bpost[- ]event\b", description))
        if is_pre != is_post:
            context["phase"] = "PRE" if is_pre else "POST"

    if context.get("phase"):
        phase = str(context["phase"]).strip().upper()
        if phase in {"PRE", "PRE-EVENT", "PRE_EVENT"}:
            context["phase"] = "PRE"
        elif phase in {"POST", "POST-EVENT", "POST_EVENT"}:
            context["phase"] = "POST"
    return context


def crawl_stac(
    url: str, all_links: list, tiff_links: list, oam_items: list,
    visited=None, data=None, max_items: int | None = None,
    max_pages: int | None = None, crawl_state: dict | None = None,
    inherited_context: dict | None = None,
):
    if visited is None:
        visited = set()
    if crawl_state is None:
        crawl_state = {"pages": 0, "capped": False, "post_next": False}
    if max_items is not None and len(all_links) >= max_items:
        crawl_state["capped"] = True
        return
    if url in visited:
        return
    visited.add(url)
    if data is None:
        data = fetch_json(url, failures=crawl_state.setdefault("failed_items", []))
    if data is None:
        return
    context = merge_stac_metadata_context(data, inherited_context)

    if data.get("type") == "FeatureCollection":
        crawl_state["pages"] += 1
        if max_pages is not None and crawl_state["pages"] > max_pages:
            crawl_state["capped"] = True
            return
        for feature in data.get("features", []):
            if max_items is not None and len(all_links) >= max_items:
                crawl_state["capped"] = True
                break
            item_href = url
            for link in feature.get("links", []):
                if link.get("rel") == "self":
                    item_href = urljoin(url, link.get("href"))
                    break
            if item_href not in all_links:
                all_links.append(item_href)
                process_item_data(item_href, feature, tiff_links, oam_items, context)

    for link in data.get("links", []):
        href, rel = link.get("href"), link.get("rel")
        if not href:
            continue
        abs_href = urljoin(url, href)
        if rel == "item" and data.get("type") != "FeatureCollection":
            if max_items is not None and len(all_links) >= max_items:
                crawl_state["capped"] = True
                continue
            if abs_href not in all_links:
                all_links.append(abs_href)
                item_data = fetch_json(abs_href, failures=crawl_state.setdefault("failed_items", []))
                if item_data:
                    process_item_data(abs_href, item_data, tiff_links, oam_items, context)
        elif rel in ["collection", "child", "next"]:
            if rel == "next":
                method = str(link.get("method") or "GET").upper()
                if method != "GET":
                    crawl_state["post_next"] = True
                    continue
                if max_pages is not None and crawl_state["pages"] >= max_pages:
                    crawl_state["capped"] = True
                    continue
                if max_items is not None and len(all_links) >= max_items:
                    crawl_state["capped"] = True
                    continue
            crawl_stac(
                abs_href, all_links, tiff_links, oam_items,
                visited=visited, max_items=max_items, max_pages=max_pages,
                crawl_state=crawl_state, inherited_context=context,
            )


@st.cache_data(show_spinner="Searching for imagery...", ttl=600)
def run_crawl(
    real_url: str,
    max_items: int | None = None,
    max_pages: int | None = None,
    retry_nonce: int = 0,
):
    # retry_nonce intentionally participates in Streamlit's cache key so the
    # explicit Retry discovery action performs a fresh crawl.
    _ = retry_nonce
    all_links = []
    tiff_links = []
    oam_items = []
    crawl_state = {"pages": 0, "capped": False, "post_next": False, "failed_items": []}
    root_data = fetch_json(real_url, failures=crawl_state["failed_items"])

    if root_data is not None and root_data.get("type") == "Feature":
        all_links.append(real_url)
        process_item_data(real_url, root_data, tiff_links, oam_items)
    elif root_data is not None:
        crawl_stac(
            real_url,
            all_links,
            tiff_links,
            oam_items,
            data=root_data,
            max_items=max_items,
            max_pages=max_pages,
            crawl_state=crawl_state,
        )

    return all_links, tiff_links, oam_items, crawl_state

# ---------- Event list and image card helpers ----------
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTH_PATTERN = r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*"


def disaster_event_date(url: str) -> tuple[int, int, int]:
    """Read (year, month, day) from an event URL. Parts the provider omits are 0."""
    parts = [part for part in urlsplit(url).path.split("/") if part]
    slug = parts[-2] if len(parts) > 1 else ""
    numeric = re.search(r"(20\d{2})-(0[1-9]|1[0-2])(?:-(\d{2}))?$", slug)
    if numeric:
        return int(numeric[1]), int(numeric[2]), int(numeric[3] or 0)
    named = re.search(rf"-({_MONTH_PATTERN})-(20\d{{2}})$", slug, re.IGNORECASE)
    if named:
        return int(named[2]), MONTHS.index(named[1][:3].title()) + 1, 0
    year = re.search(r"(20\d{2})$", slug)
    return (int(year[1]), 0, 0) if year else (0, 0, 0)


def disaster_event_label(title: str, url: str, provider: str) -> str:
    """Name events from both providers the same way: "Name (Oct 2026) · Provider"."""
    name = re.sub(r"^Planet Crisis Response\s*[—–-]\s*", "", title.strip())
    name = re.sub(r"\s*\([^()]*20\d{2}\)$", "", name)
    name = re.sub(rf"\s+(?:{_MONTH_PATTERN}\s+)?20\d{{2}}$", "", name)
    year, month, _day = disaster_event_date(url)
    when = f"{MONTHS[month - 1]} {year}" if month else str(year or "")
    return f"{name} ({when}) · {provider}" if when else f"{name} · {provider}"


def build_disaster_event_list(events_by_provider: dict[str, list[dict]]) -> list[dict]:
    """Merge provider event lists, newest first."""
    merged = [
        {
            "url": event["url"],
            "label": disaster_event_label(event["title"], event["url"], provider),
        }
        for provider, events in events_by_provider.items()
        for event in events
    ]
    return sorted(merged, key=lambda event: disaster_event_date(event["url"]), reverse=True)


def describe_image_count(total: int, before: int, after: int) -> str:
    """Summarise a selection in one line, e.g. "6 images: 1 before, 5 after"."""
    line = f"{total} image" + ("" if total == 1 else "s")
    known = [f"{count} {word}" for count, word in ((before, "before"), (after, "after")) if count]
    if known and before + after < total:
        known.append(f"{total - before - after} not labelled")
    return f"{line}: {', '.join(known)}" if known else line


def duplicate_badge(result: dict | None) -> tuple[str, str]:
    """Return a short card label and badge colour for a duplicate-check result."""
    if not result:
        return "Not checked", "gray"
    status = result.get("status_str", "")
    if result.get("exists"):
        if "unknown" in status:
            return "Possible duplicate", "orange"
        return "Already on OpenAerialMap", "orange"
    if result.get("error"):
        return "Could not check", "red"
    if status.startswith("Inconclusive"):
        return "Check incomplete", "orange"
    if result.get("note"):
        return "Same place, different date", "blue"
    return "Not found on OpenAerialMap", "green"


def preview_image_html(url: str, alt: str) -> str:
    """Show the whole preview in a fixed shape, so cards line up without cropping."""
    return (
        f'<img src="{escape(url, quote=True)}" alt="{escape(alt, quote=True)}" loading="lazy" '
        'style="display:block;width:100%;aspect-ratio:4/3;object-fit:contain;'
        'background:rgba(128,128,128,.12);border-radius:6px">'
    )


# ---------- Streamlit Main Application UI ----------
st.set_page_config(
    page_title="Disaster images for OpenAerialMap", layout="wide", initial_sidebar_state="collapsed"
)

st.title("Find disaster images for OpenAerialMap")
st.markdown(
    "Choose a disaster, look at the satellite images, then open the OpenAerialMap upload form "
    "with the details filled in. Nothing is uploaded until you submit that form."
)

active_workflow = ui.tabs(
    options=["Disaster events", "More tools"],
    value="Disaster events",
    label="Workflow",
    variant="line",
    key="active-workflow-tabs",
)

source_mode = "Disaster events"
if active_workflow == "More tools":
    source_mode = st.radio(
        "Choose a tool",
        ["Open a catalog link", "Browse a public S3 folder", "Prepare a local file"],
        horizontal=True,
        key="source_mode",
    )

if source_mode == "Prepare a local file":
    st.header("Prepare local imagery")
    st.caption(
        "Run a local raster preflight, review the result, and continue to the official OAM uploader when ready."
    )
    st.markdown("#### Three-step preflight")
    step_columns = st.columns(3)
    stage_content = [
        ("01", "Inspect", "Run the generated GDAL command in OSGeo4W Shell."),
        ("02", "Validate", "Paste metadata and file size to check the raster."),
        ("03", "Publish manually", "Continue to OAM only after reviewing the results."),
    ]
    for column, (number, heading, description) in zip(step_columns, stage_content):
        with column:
            with st.container():
                st.markdown(f"**{number} · {heading}**")
                st.caption(description)
    st.markdown("**Privacy boundary**")
    st.caption(
        "The hosted app receives only the path and report you paste—not your raster bytes. "
        "Reports may contain local paths or metadata; review before pasting. Commands run "
        "on the Windows computer that holds the imagery, in QGIS / OSGeo4W Shell."
    )

    source_path = st.text_input(
        "1 · Local raster path",
        placeholder=r"D:\orthobekasigeotiff.tif",
        key="preflight_path",
        help="Paste the full path. Quotes copied from File Explorer are accepted.",
    )
    source_value = source_path.strip().strip('"')
    source_key = ntpath.normcase(ntpath.normpath(source_value)) if source_value else ""

    if source_value and not ntpath.isabs(source_value):
        st.error("Use the full absolute Windows path copied from File Explorer, for example D:\\orthomosaic.tif.")
    elif source_value:
        shell_commands = build_osgeo4w_commands(source_value)
        with st.container():
            st.markdown("**Run local inspection**")
            st.markdown("**2 · Open OSGeo4W Shell and run this one-line command**")
            st.caption(
                "Open OSGeo4W Shell from the Windows Start menu. You do not need to start Streamlit locally; "
                "this single command runs directly against your local raster."
            )
            st.code(shell_commands["run_all"], language="shell")
            st.caption(
                "The command checks GDAL and COG-driver availability, saves the complete JSON report, "
                "copies it to your clipboard, and prints the exact file size in bytes. "
                "Return to Streamlit and paste the clipboard contents directly into the report box. "
                "Do not paste through Word, ChatGPT, or another editor. If clipboard copying fails, "
                "open %USERPROFILE%\\gdal-report.json in File Explorer and copy its contents from Notepad."
            )
            st.caption("This command runs on your Windows computer. The hosted app never reads your local raster.")

    with st.container():
        st.markdown("**Review the report**")
        with st.form("oam_gdal_report_form", clear_on_submit=False):
            report_text = st.text_area(
                "3 · Paste the complete gdalinfo -json report",
                height=260,
                placeholder="Paste the JSON copied by the OSGeo4W command, starting with { and ending with }.",
                key="osgeo4w_gdalinfo_report",
            )
            file_size_text = st.text_input(
                "File size in bytes",
                placeholder="Paste the number printed by the PowerShell command",
                key="osgeo4w_file_size_bytes",
            )
            analyse_report = st.form_submit_button("Analyse GDAL report", type="primary")

    if analyse_report:
        st.session_state.pop("osgeo4w_oam_prefill", None)
        st.session_state.pop("osgeo4w_report_error", None)
        try:
            if not source_key:
                raise ValueError("Paste the local raster path before analysing its report.")
            info = parse_oam_gdalinfo_report(report_text)
            path_match = gdal_report_matches_path(info, source_value)
            if path_match is False:
                raise ValueError(
                    "The pasted GDAL report identifies a different file. Re-run the generated "
                    "gdalinfo command for the path currently entered above."
                )
            size_value = file_size_text.strip().replace(",", "")
            file_size_bytes = int(size_value) if size_value else None
            if file_size_bytes is not None and file_size_bytes <= 0:
                raise ValueError("File size must be a positive number of bytes.")
            st.session_state["osgeo4w_report_result"] = {
                "path": source_key,
                "info": info,
                "file_size": file_size_bytes,
                "path_verified": path_match,
            }
        except Exception as exc:
            st.session_state.pop("osgeo4w_report_result", None)
            st.session_state["osgeo4w_report_error"] = str(exc)

    report_error = st.session_state.get("osgeo4w_report_error")
    if report_error:
        st.error(f"Could not analyse the GDAL report: {report_error}")

    report_result = st.session_state.get("osgeo4w_report_result")
    if report_result and report_result.get("path") != source_key:
        st.session_state.pop("osgeo4w_oam_prefill", None)
        st.warning("The path has changed since this report was analysed. Run the generated commands and submit a fresh report for the new path.")
    elif report_result and source_key:
        info = report_result["info"]
        file_size_bytes = report_result.get("file_size")
        if report_result.get("path_verified") is None:
            st.warning("This GDAL report did not include an absolute source path, so the report-to-path match could not be verified. Confirm it came from the file entered above.")
        bands = info.get("bands") or []
        width, height = info.get("size") or [0, 0]
        crs = info.get("coordinateSystem") or {}
        crs_id = crs.get("id") or {}
        epsg = crs_id.get("code") if isinstance(crs_id, dict) else crs_id
        image_structure = (info.get("metadata") or {}).get("IMAGE_STRUCTURE") or {}
        decoded = _local_decoded_bytes(info)
        suggested_product = suggest_oam_product_type(info)

        st.markdown("### 4 · What GDAL reports")
        metric_cols = st.columns(4)
        metric_cols[0].metric("Raster dimensions", f"{width:,} × {height:,}" if width and height else "Unknown")
        metric_cols[1].metric("Bands", str(len(bands)))
        metric_cols[2].metric("CRS", f"EPSG:{epsg}" if epsg else ("Declared" if crs.get("wkt") or crs.get("projjson") else "Missing"))
        metric_cols[3].metric("File size", format_bytes(file_size_bytes) if file_size_bytes is not None else "Not supplied")
        if decoded is not None:
            st.caption(
                f"Estimated decoded size: {decoded / 1_000_000_000:.2f} GB · "
                f"compression: {image_structure.get('COMPRESSION', 'not reported')} · "
                f"COG layout: {image_structure.get('LAYOUT', 'not reported')}"
            )
        st.markdown("**Band details**")
        for band in bands:
            block = band.get("block") or []
            overview = band.get("overviews") or []
            st.markdown(
                f"- Band {band.get('band', '?')}: **{band.get('type', 'unknown')}** · "
                f"{band.get('colorInterpretation', 'unknown')} · "
                f"block {block[0]}×{block[1] if len(block) > 1 else '?'} · "
                f"{len(overview)} overview level(s)"
            )
            if band.get("noDataValue") is not None:
                st.caption(f"Band {band.get('band', '?')} NoData: {band['noDataValue']}")
            if band.get("description"):
                st.caption(f"Band {band.get('band', '?')} description: {band['description']}")

        with st.expander("Full GDAL georeferencing and metadata"):
            st.json({
                "driver": info.get("driverShortName") or info.get("driver"),
                "size": info.get("size"),
                "geoTransform": info.get("geoTransform"),
                "coordinateSystem": info.get("coordinateSystem"),
                "cornerCoordinates": info.get("cornerCoordinates"),
                "wgs84Extent": info.get("wgs84Extent"),
                "imageStructure": image_structure,
            })

        st.markdown("### 5 · Check against current OAM ingestion")
        st.caption(
            "The checks mirror the current HOTOSM uploader pipeline: GeoTIFF input, declared CRS, "
            "the default 100 GiB upload ceiling, and product-aware raster handling. The server still performs final validation."
        )
        product_choice = st.selectbox(
            "Product type",
            options=["Auto-detect in OAM", *OAM_SUPPORTED_PRODUCTS],
            index=0,
            key="osgeo4w_product_type",
            help="OAM detects the type from raster metadata and pixels. Choose an override only when you know the data type.",
        )
        effective_product = suggested_product if product_choice == "Auto-detect in OAM" else product_choice
        st.caption(
            f"Metadata-only suggestion: {suggested_product}. "
            "OAM also samples pixels for some four-band inputs; choose an override only when you know the source product type."
        )
        validation = validate_local_oam_raster(info, effective_product, file_size_bytes)
        size_override_confirmed = False
        if file_size_bytes is not None and file_size_bytes > OAM_MAX_UPLOAD_BYTES:
            size_override_confirmed = st.checkbox(
                "I confirmed with the OAM operator that this deployment's MAX_UPLOAD_BYTES setting is higher than this file size.",
                key=f"osgeo4w_upload_limit_override::{source_key}::{file_size_bytes}",
            )
        checks_for_ui = []
        for check in validation["checks"]:
            if check["name"] == "Source file size" and size_override_confirmed:
                check = {
                    **check,
                    "status": "WARN",
                    "detail": check["detail"] + " You confirmed a higher limit with the OAM operator.",
                }
            checks_for_ui.append(check)
        for check_index, check in enumerate(checks_for_ui):
            variant = {"PASS": "default", "WARN": "secondary", "FAIL": "destructive", "INFO": "secondary"}[check["status"]]
            ui.badge(check["status"], variant=variant, key=f"osgeo4w-oam-check-{check_index}")
            st.markdown(f"**{check['name']}**  \n{check['detail']}")
        hard_fails = [item for item in checks_for_ui if item["status"] == "FAIL"]
        size_verified = file_size_bytes is not None and (
            file_size_bytes <= OAM_MAX_UPLOAD_BYTES or size_override_confirmed
        )
        if hard_fails:
            st.error("Do not upload this file yet. Resolve the failed checks, then inspect the resulting file again.")
        elif not size_verified:
            st.warning("The file-size check is incomplete or exceeds the upstream default. Confirm any deployment override before preparing the OAM handoff.")
        elif size_override_confirmed:
            st.warning("The file exceeds the upstream default, but you confirmed the deployed OAM upload limit with its operator.")
        elif validation["status"] == "WARN":
            st.warning("No hard raster failure was found, but review the warnings. OAM performs the authoritative validation during upload.")
        else:
            st.success("The supplied report passes the local OAM preflight checks.")

        driver = str(info.get("driverShortName") or info.get("driver") or "").upper()
        crs_ok = bool(crs.get("wkt") or crs.get("projjson") or crs.get("id"))
        source_stem = ntpath.splitext(ntpath.basename(source_value))[0] or "imagery"
        default_output = ntpath.join(ntpath.dirname(source_value), source_stem + "_oam_ready.tif")
        needs_conversion = driver != "GTIFF" or not crs_ok
        geotransform_ok = has_usable_geotransform(info)
        st.markdown("### 6 · Local correction / preparation commands")
        if not geotransform_ok:
            st.error(
                "GDAL did not report a usable affine geotransform. Do not try to fix this by assigning an EPSG code: "
                "that labels coordinates but cannot create missing pixel-to-ground coordinates. Restore the correct "
                "georeferencing or world file in QGIS, then inspect the raster again."
            )
        elif needs_conversion:
            st.warning(
                "This source is not yet an OAM-ready GeoTIFF with a declared CRS. "
                "Create a separate output, then paste that output path above and analyse it again."
            )
            st.warning(
                "Conversion creates a separate GeoTIFF without forced compression or overviews. "
                "Its output can be much larger than the source, especially if the source was compressed. "
                "Do not run it unless conversion is needed; inspect the output's exact size and GDAL report before uploading."
            )
            confirmed_epsg = ""
            if not crs_ok:
                confirmed_epsg = st.text_input(
                    "Verified source EPSG code (only if you know the original CRS)",
                    placeholder="Example: 4326",
                    key="osgeo4w_confirmed_epsg",
                    help="This assigns a CRS label; it does not reproject coordinates. Never guess this value.",
                )
            output_path = st.text_input(
                "New output path",
                value=default_output,
                key="osgeo4w_output_path",
            )
            if crs_ok or confirmed_epsg.strip():
                try:
                    command = build_oam_tiff_copy_command(source_value, output_path, confirmed_epsg)
                    st.code(command, language="shell")
                    st.caption(
                        "This creates a separate GeoTIFF without forcing compression or overviews. "
                        "It preserves source pixel values, dimensions and bands; the output may be larger. "
                        "The command refuses to overwrite. If supplied, -a_srs assigns the verified source CRS; it does not reproject."
                    )
                    verify = build_osgeo4w_verify_commands(output_path)
                    with st.expander("Commands to verify the new output"):
                        st.code(verify["report_file"], language="shell")
                        st.code(verify["copy_report"], language="shell")
                        st.code(verify["size"], language="shell")
                        st.caption("Paste the output path into step 1, run both report commands, then analyse the fresh report.")
                except ValueError as exc:
                    st.error(str(exc))
            elif not crs_ok:
                st.error("No conversion command is generated until you provide the verified source EPSG code. Do not guess.")
        else:
            st.success("The source is already a GeoTIFF with a declared CRS. You can upload it as-is; OAM creates its own COG.")
            st.caption("Do not create a local COG just for OAM. OAM generates its own COG after upload; a local copy can increase file size, so preserve and upload the original when it passes preflight.")
        st.markdown("### 7 · Open the OAM uploader")
        st.caption(
            "No separate metadata form is needed in this workbench. Open the official uploader directly; "
            "OAM will guide you through any information required for the upload."
        )
        if hard_fails or not size_verified:
            st.info("Complete the failed or missing raster checks before opening the uploader.")
        else:
            st.success("The local raster preflight is complete. You can continue in the official OAM uploader.")
            st.link_button("Open official OAM uploader", OAM_UPLOAD_URL)
            st.warning(
                "In OAM, choose **Upload a file**, select the same GeoTIFF you inspected, "
                "review the uploader's required fields, and submit manually. This app does not upload the file."
            )
            st.caption(
                "OAM handles validation, COG creation, metadata extraction, and STAC registration after submission."
            )

else:
    if source_mode == "Browse a public S3 folder":
        with st.container(border=True):
            st.subheader("Browse a public S3 folder")
            st.caption("For public S3 Open Data buckets. The bucket-browser #prefix is read in your browser; imagery is never downloaded by this app.")
            s3_browser_url = st.text_input(
                "S3 bucket-browser URL",
                value="http://st-vvhr-opendata.s3-website.us-west-2.amazonaws.com/#prefix=disasters%2FFlood%20in%20Nepal%20(Disasters%20Charter%20Activation%201052)%2C%202026%2F",
                key="s3_browser_url",
            )
            exclude_masks = st.checkbox("Exclude MASKS/LINEAGE folders", value=True, key="exclude_s3_artifacts")

            bucket, region, prefix = parse_s3_browser_url(s3_browser_url)
            if not bucket:
                st.error("Use an AWS S3 website browser URL with a #prefix= fragment.")
            elif st.button("List public imagery objects", type="primary"):
                try:
                    with st.spinner(f"Listing s3://{bucket}/{prefix} ..."):
                        objects = list_public_s3_objects(bucket, region, prefix)
                    source_kind = classify_s3_source_objects(objects, exclude_masks_lineage=exclude_masks)
                    tiffs = filter_tiff_objects(objects, exclude_masks_lineage=exclude_masks)
                    st.session_state["remote_s3_results"] = {
                        "bucket": bucket, "region": region, "prefix": prefix, "objects": tiffs,
                        "all_objects": objects, "source_kind": source_kind,
                        "browser_url": s3_browser_url,
                    }
                except Exception as exc:
                    st.error(f"Could not list the public S3 prefix: {exc}")


        s3_results = st.session_state.get("remote_s3_results")
        if s3_results and s3_results.get("objects"):
            st.success(f"Found {len(s3_results['objects'])} GeoTIFF object(s).")
            st.caption("Source facts are limited to the public S3 object listing. Last modified is shown for reference only and is not treated as acquisition time.")
            for idx, obj in enumerate(s3_results["objects"], 1):
                key = obj["key"]
                object_url = public_s3_object_url(s3_results["bucket"], s3_results["region"], key)
                with st.expander(f"{idx}. {key.rsplit('/', 1)[-1]} · {format_bytes(obj.get('size_bytes'))}"):
                    st.code(object_url, language=None)
                    st.caption(f"S3 last modified: {obj.get('last_modified') or 'not reported'}")
                    if s3_results["bucket"] == SPACE_EYE_BUCKET:
                        st.markdown(f"**Provider:** {SPACE_EYE_PROVIDER}\n\n**Platform:** {SPACE_EYE_PLATFORM}\n\n**Sensor:** {SPACE_EYE_SENSOR}\n\n**License:** {SPACE_EYE_LICENSE}")
                    else:
                        st.markdown("The provider and license are not known. Check them at the source and fill them in yourself.")
                    prefill = public_s3_oam_prefill(
                        bucket=s3_results["bucket"], key=key, object_url=object_url, source_browser_url=s3_results["browser_url"]
                    )
                    st.link_button("Prepare OAM v2 upload", prefill)
                    st.caption("The handoff uses OAM's documented source_url flow. OAM requires a valid acquisition date before submission; this app leaves it blank unless source evidence provides one. S3 LastModified is not treated as capture time.")
        elif s3_results is not None:
            if s3_results.get("source_kind") == "ARCHIVE_ONLY":
                archive_names = [
                    obj["key"].rsplit("/", 1)[-1]
                    for obj in s3_results.get("all_objects", [])
                    if str(obj.get("key", "")).lower().endswith(".zip")
                ]
                st.warning(
                    "This public prefix exposes an imagery archive, not a direct TIFF object. "
                    "The archive may contain GeoTIFF imagery, but the S3 object listing cannot see inside it. "
                    "OAM v2 accepts direct public TIFF URLs and a narrow ODM `all.zip` special case; it does not "
                    "accept arbitrary commercial imagery ZIP archives."
                )
                if archive_names:
                    st.caption("Detected archive(s): " + ", ".join(archive_names[:5]))
                    archive_key = next(
                        obj["key"] for obj in s3_results.get("all_objects", [])
                        if str(obj.get("key", "")).lower().endswith(".zip")
                    )
                    archive_url = public_s3_object_url(
                        s3_results["bucket"], s3_results["region"], archive_key
                    )
                    st.markdown("**Remote GDAL access (no full ZIP download)**")
                    st.caption(
                        "GDAL can stream a member from this public ZIP through `/vsicurl/` + `/vsizip/`. "
                        "The app does not extract or upload the archive."
                    )
                    st.code(build_remote_vsizip_path(archive_url), language="text")
                    verified_member = spaceeye_verified_archive_member(archive_key)
                    proxy_base_url = os.getenv("OAM_ARCHIVE_PROXY_BASE_URL", "").strip()
                    if verified_member:
                        st.markdown("**Verified archive member**")
                        st.code(build_remote_vsizip_path(archive_url, verified_member), language="text")
                        st.caption(
                            "This exact member was verified with GDAL as a GeoTIFF (29,560 × 36,720, "
                            "WGS 84 / EPSG:4326). Its TIFF acquisition timestamp is "
                            f"`{SPACE_EYE_VERIFIED_TIFF_DATETIME}`; the source output does not state a timezone, "
                            "so the app does not pass this timestamp to OAM."
                        )
                        if proxy_base_url:
                            proxy_url = build_archive_proxy_url(proxy_base_url, archive_url, verified_member)
                            st.markdown("**OAM-ready HTTPS TIFF URL**")
                            st.code(proxy_url, language="text")
                            st.caption(
                                "This URL is OAM-ready only when the configured archive proxy is publicly "
                                "reachable by OAM. The proxy streams the selected TIFF member from S3 using "
                                "HTTP Range requests; it does not expose the GDAL virtual path."
                            )
                            prefill = build_oam_prefill_url(
                                title="SpaceEye-T " + archive_key.rsplit("/", 1)[-1],
                                source_url=proxy_url,
                                provider=SPACE_EYE_PROVIDER,
                                platform=SPACE_EYE_PLATFORM,
                                sensor=SPACE_EYE_SENSOR,
                                license=SPACE_EYE_LICENSE,
                                external_id=f"spaceeye-t:{archive_key}:{verified_member}",
                                external_url=s3_results["browser_url"],
                            )
                            st.link_button("Prepare OAM v2 upload", prefill)
                        else:
                            st.info(
                                "Archive proxy not configured. Set OAM_ARCHIVE_PROXY_BASE_URL to the public "
                                "HTTPS base URL of the standalone archive proxy to enable the direct TIFF URL "
                                "and OAM handoff. No fake .TIF URL is generated."
                            )
                    else:
                        st.caption(
                            "Append the exact path inside the ZIP after the final `/` once you inspect the archive. "
                            "This is a local GDAL/QGIS access path, not an OAM `source_url`."
                        )
                st.info(
                    "The ZIP itself is not an OAM source_url. When an archive proxy is configured, the app can "
                    "hand OAM a real HTTPS URL that serves the verified TIFF member. Without that deployment, "
                    "no misleading OAM handoff is generated. The app never bulk-downloads the archive."
                )
            else:
                st.info("No GeoTIFFs matched this prefix and filter.")

    root_url_input = None
    if source_mode == "Disaster events":
        with st.spinner("Loading disaster events..."):
            events_by_provider = {
                "Planet": load_planet_disaster_events(PLANET_DISASTER_CATALOG_URL),
                "Vantor": load_vantor_open_data_events(VANTOR_OPEN_DATA_CATALOG_URL),
            }
        for provider, provider_events in events_by_provider.items():
            if not provider_events:
                st.warning(f"The {provider} event list could not be loaded. Try again in 10 minutes.")
        event_labels = {
            event["url"]: event["label"] for event in build_disaster_event_list(events_by_provider)
        }
        event_urls = list(event_labels)
        # Streamlit forgets a widget that is not on screen, so remember the choice.
        last_event = st.session_state.get("last_disaster_event")
        root_url_input = st.selectbox(
            "Choose a disaster",
            options=event_urls,
            format_func=lambda url: event_labels.get(url, url),
            index=event_urls.index(last_event) if last_event in event_urls else None,
            placeholder="Newest first. Type a country or disaster to search.",
            key="disaster_event",
        )
        st.session_state["last_disaster_event"] = root_url_input

    if source_mode == "Open a catalog link":
        with st.container():
            st.subheader("Open a catalog link")
            st.caption("For any STAC catalog, collection, item or STAC Browser link.")
            with st.expander("Find a public STAC catalog", expanded=False):
                st.caption(
                    "Search the public catalog directory maintained by OpenGeo. "
                    "Catalog metadata is discoverable here; individual assets may still have separate access or license terms."
                )
                if st.button("Load public catalog directory", key="load-public-stac-catalogs"):
                    try:
                        with st.spinner("Loading public STAC catalog directory..."):
                            st.session_state["public_stac_catalogs"] = load_public_stac_catalogs()
                        st.session_state.pop("public_stac_catalogs_error", None)
                    except Exception as exc:
                        st.session_state["public_stac_catalogs_error"] = str(exc)
                catalog_error = st.session_state.get("public_stac_catalogs_error")
                if catalog_error:
                    st.warning(f"Could not load the OpenGeo catalog directory: {catalog_error}. You can still paste a STAC URL below.")
                catalogs = st.session_state.get("public_stac_catalogs", [])
                if catalogs:
                    catalog_query = st.text_input("Search catalog name or description", key="stac_catalog_query")
                    matching_catalogs = filter_public_stac_catalogs(catalogs, catalog_query)
                    if matching_catalogs:
                        selected_index = st.selectbox(
                            "Public catalogs",
                            options=list(range(len(matching_catalogs))),
                            format_func=lambda index: matching_catalogs[index]["title"],
                            key="stac_catalog_selection",
                        )
                        selected_catalog = matching_catalogs[selected_index]
                        st.caption(selected_catalog["summary"] or "No summary is provided in the registry.")
                        registry_updated = selected_catalog.get("updated")
                        if registry_updated:
                            st.caption(f"Registry record updated: {registry_updated[:10]} · "
                                       f"{'STAC API' if selected_catalog['is_api'] else 'Static STAC catalog'}")
                        if st.button("Use selected catalog", key="use-selected-stac-catalog"):
                            st.session_state["stac_catalog_url"] = selected_catalog["url"]
                    else:
                        st.info("No public catalog matches that search.")

            root_url_input = st.text_input(
                "Catalog or image link",
                placeholder="https://example.org/catalog.json",
                key="stac_catalog_url",
            )

    if root_url_input:
        real_url = normalize_planet_disaster_browser_url(extract_real_stac_url(root_url_input))
        event_prefix = extract_event_name_from_url(real_url)

        if real_url != st.session_state["last_processed_url"]:
            st.session_state["stac_retry_nonce"] = 0
            st.session_state["oam_duplicates"] = {}
            st.session_state["location_filter_bbox"] = None
            st.session_state["pending_drawing"] = None
            st.session_state.pop("active_stac_search", None)
            st.session_state["visible_images"] = IMAGES_PER_PAGE
            st.session_state["last_processed_url"] = real_url

        crawl_url = real_url
        if is_planet_disaster_root_url(real_url) or is_vantor_open_data_root_url(real_url):
            st.info("This link lists many disasters. Pick one in the Disaster events tab instead.")
            crawl_url = None

        use_api_search = source_mode == "Open a catalog link" and st.checkbox(
            "Search this catalog with filters",
            key="use_stac_api_search",
            help="Works only for a STAC API that advertises an HTTPS GET search link.",
        )
        if use_api_search and crawl_url:
            try:
                with st.spinner("Checking STAC API search capabilities..."):
                    stac_root = fetch_stac_api_root(real_url)
                search_endpoint = find_stac_search_endpoint(real_url, stac_root)
                st.caption(f"STAC Item Search endpoint: {search_endpoint}")
                st.caption(
                    f"To keep discovery responsive, this search stops after {STAC_SEARCH_MAX_ITEMS:,} items "
                    f"or {STAC_SEARCH_MAX_PAGES} pages, whichever comes first."
                )
                with st.form("stac_api_search_form", clear_on_submit=False):
                    search_bbox = st.text_input(
                        "Area bbox (optional, WGS84)",
                        placeholder="west,south,east,north · e.g. 106.6,-6.5,107.1,-6.0",
                    )
                    search_datetime = st.text_input(
                        "Date or date interval (optional)",
                        placeholder="2026-01-01/2026-03-31",
                        help="Use an RFC 3339 timestamp or interval supported by the STAC API.",
                    )
                    search_collections = st.text_input(
                        "Collection IDs (optional, comma-separated)",
                        placeholder="sentinel-2-l2a,landsat-c2-l2",
                    )
                    search_limit = st.number_input(
                        "Maximum items per page",
                        min_value=1,
                        max_value=1000,
                        value=100,
                        step=25,
                    )
                    submit_search = st.form_submit_button("Search STAC API", type="primary")
                if submit_search:
                    try:
                        requested_url = build_stac_search_url(
                            search_endpoint,
                            bbox=search_bbox,
                            datetime_range=search_datetime,
                            collections=search_collections,
                            limit=search_limit,
                        )
                        st.session_state["active_stac_search"] = {
                            "root": real_url,
                            "url": requested_url,
                        }
                    except ValueError as exc:
                        st.error(str(exc))
                active_search = st.session_state.get("active_stac_search") or {}
                if active_search.get("root") == real_url and active_search.get("url"):
                    crawl_url = active_search["url"]
                    st.caption("Search URL: " + crawl_url)
                else:
                    crawl_url = None
                    st.info("Set any filters you need, then submit the STAC API search form.")
            except Exception as exc:
                crawl_url = None
                st.error(f"Could not prepare STAC API search: {exc}. You can turn this option off to browse the catalog links.")

        all_links, tiff_links, oam_items = [], [], []
        crawl_state = {"pages": 0, "capped": False, "post_next": False, "failed_items": []}
        retry_nonce = st.session_state.get("stac_retry_nonce", 0)
        if crawl_url:
            with st.spinner("Loading images. A large event can take half a minute..."):
                if use_api_search:
                    all_links, tiff_links, oam_items, crawl_state = run_crawl(
                        crawl_url,
                        max_items=STAC_SEARCH_MAX_ITEMS,
                        max_pages=STAC_SEARCH_MAX_PAGES,
                        retry_nonce=retry_nonce,
                    )
                elif is_planet_disaster_catalog_url(real_url) or is_vantor_open_data_catalog_url(real_url):
                    all_links, tiff_links, oam_items, crawl_state = run_crawl(
                        crawl_url, max_items=PLANET_DISASTER_MAX_ITEMS, retry_nonce=retry_nonce
                    )
                else:
                    all_links, tiff_links, oam_items, crawl_state = run_crawl(crawl_url, retry_nonce=retry_nonce)
            if crawl_state.get("capped"):
                if (is_planet_disaster_catalog_url(real_url) or is_vantor_open_data_catalog_url(real_url)) and not use_api_search:
                    source_name = "Planet" if is_planet_disaster_catalog_url(real_url) else "Vantor"
                    st.warning(
                        f"This {source_name} event has more than {PLANET_DISASTER_MAX_ITEMS} images. "
                        f"Only the first {PLANET_DISASTER_MAX_ITEMS} are shown."
                    )
                else:
                    st.warning(
                        f"Discovery reached its safety cap ({STAC_SEARCH_MAX_ITEMS:,} items or "
                        f"{STAC_SEARCH_MAX_PAGES} pages). Narrow the bbox, date interval, or collections to inspect a smaller result set."
                    )
            if crawl_state.get("post_next"):
                st.warning(
                    "This STAC API returned a POST-only pagination link. The current workbench follows GET pagination only, so discovery stopped before that page."
                )

            failed_items = crawl_state.get("failed_items", [])
            if failed_items:
                st.warning(
                    f"{len(failed_items)} request(s) failed, so some images may be missing below."
                )
                with st.expander(f"View {len(failed_items)} failed request(s)"):
                    for failure in failed_items:
                        st.markdown(f"**{failure['url']}**")
                        st.caption(
                            f"Attempts: {failure['attempts']} · Last error: {failure['error']}"
                        )
                if st.button("Try again", key="retry-stac-discovery"):
                    st.session_state["stac_retry_nonce"] = retry_nonce + 1
                    st.rerun()

        if crawl_url and all_links:
            group_by_location = st.toggle("Show on a map and filter by area")

            if group_by_location:
                st.caption("Draw a box on the map, then select Apply filter to keep only the images it touches.")
                items_with_bbox = [m for m in oam_items if parse_bbox_2d(m.get("bbox"))]
                if items_with_bbox:
                    parsed_bboxes = [parse_bbox_2d(m["bbox"]) for m in items_with_bbox]
                    all_lons = [b[0] for b in parsed_bboxes] + [b[2] for b in parsed_bboxes]
                    all_lats = [b[1] for b in parsed_bboxes] + [b[3] for b in parsed_bboxes]
                    fmap = folium.Map()
                    fmap.fit_bounds([[min(all_lats), min(all_lons)], [max(all_lats), max(all_lons)]])
                    for m in items_with_bbox:
                        b = parse_bbox_2d(m["bbox"])
                        folium.Rectangle(
                            bounds=[[b[1], b[0]], [b[3], b[2]]],
                            color="blue", weight=1, fill=True, fill_opacity=0.1,
                            tooltip=m["title"],
                        ).add_to(fmap)

                    Draw(
                        export=False,
                        draw_options={"rectangle": True, "polygon": False, "circle": False, "marker": False},
                        edit_options={"edit": False},
                    ).add_to(fmap)

                    map_data = st_folium(fmap, height=380, use_container_width=True, key="location_filter_map")

                    if map_data and map_data.get("last_active_drawing"):
                        st.session_state["pending_drawing"] = map_data["last_active_drawing"]

                    col_apply, col_clear = st.columns([1, 1])
                    with col_apply:
                        if st.button("Apply filter"):
                            drawn = st.session_state.get("pending_drawing")
                            if drawn and drawn.get("geometry", {}).get("type") == "Polygon":
                                coords = drawn["geometry"]["coordinates"][0]
                                lons = [c[0] for c in coords]
                                lats = [c[1] for c in coords]
                                st.session_state["location_filter_bbox"] = (min(lons), min(lats), max(lons), max(lats))
                    with col_clear:
                        if st.button("Clear filter"):
                            st.session_state["location_filter_bbox"] = None
                            st.session_state["pending_drawing"] = None

            active_filter = st.session_state["location_filter_bbox"] if group_by_location else None
            if active_filter:
                filtered_item_urls = {
                    m["item_url"] for m in oam_items if bbox_intersects(m.get("bbox"), active_filter)
                }
                display_tiff_links = [e for e in tiff_links if e["item_url"] in filtered_item_urls]
                display_oam_items = [m for m in oam_items if m["item_url"] in filtered_item_urls]
            else:
                display_tiff_links = tiff_links
                display_oam_items = oam_items

            pre_items = [e for e in display_tiff_links if get_item_phase(e) == "PRE"]
            post_items = [e for e in display_tiff_links if get_item_phase(e) == "POST"]
            all_items = list(display_tiff_links)

            usable_items = sorted(
                (meta for meta in display_oam_items if meta.get("image_source_url")),
                key=lambda meta: str(meta.get("raw_datetime") or ""),
                reverse=True,
            )
            st.subheader(describe_image_count(len(usable_items), len(pre_items), len(post_items)))
            without_file = len(display_oam_items) - len(usable_items)
            if without_file:
                st.caption(
                    f"{without_file} more {'has' if without_file == 1 else 'have'} no usable image file, "
                    f"so {'it is' if without_file == 1 else 'they are'} not shown."
                )

            duplicate_results = st.session_state["oam_duplicates"]
            for meta in display_oam_items:
                result = duplicate_results.get(meta["item_url"]) or {}
                meta["oam_duplicate_status"] = result.get("status_str", "Not checked")
                meta["oam_duplicate_note"] = result.get("note", "")
                meta["oam_existing_link"] = result.get("link", "")

            tab_images, tab_tm, tab_adv = st.tabs(["Images", "Use in mapping tools", "Raw links"])

            with tab_images:
                if usable_items:
                    phase_filter = "All"
                    if pre_items and post_items:
                        phase_filter = st.radio(
                            "Show", ["All", "Before", "After"], horizontal=True, key="image_phase_filter"
                        )
                    wanted_phase = {"Before": "PRE", "After": "POST"}.get(phase_filter)
                    matching_items = [
                        meta for meta in usable_items
                        if wanted_phase is None or get_item_phase(meta) == wanted_phase
                    ]
                    shown_items = matching_items[:st.session_state.get("visible_images", IMAGES_PER_PAGE)]

                    # Failed checks stay in the list, so the same button retries them.
                    unchecked = [
                        meta for meta in shown_items
                        if (duplicate_results.get(meta["item_url"]) or {"error": True}).get("error")
                    ]
                    if unchecked:
                        subject = "this image is" if len(unchecked) == 1 else f"these {len(unchecked)} images are"
                        check_label = f"Check if {subject} already on OpenAerialMap"
                        if all(meta["item_url"] in duplicate_results for meta in unchecked):
                            check_label = f"Try again: {len(unchecked)} could not be checked"
                        if st.button(check_label, type="primary", key="check-oam-duplicates"):
                            progress_bar = st.progress(0, text="Checking OpenAerialMap...")
                            for index, meta in enumerate(unchecked, 1):
                                duplicate_results[meta["item_url"]] = check_oam_duplicate(meta)
                                progress_bar.progress(index / len(unchecked), text=f"Checked {index} of {len(unchecked)}")
                                time.sleep(0.10)
                            st.rerun()
                    else:
                        st.caption(
                            "Checked. Uploads that OpenAerialMap has not published yet cannot be found by this check."
                        )

                    def render_image_card(meta: dict):
                        result = duplicate_results.get(meta["item_url"])
                        phase = {"PRE": "Before", "POST": "After"}.get(get_item_phase(meta))
                        day = parse_utc_day(meta.get("raw_datetime"))
                        day_text = f"{day.day} {MONTHS[day.month - 1]} {day.year}" if day else "Date unknown"
                        with st.container(border=True, height="stretch"):
                            if meta.get("thumbnail_url"):
                                st.html(preview_image_html(
                                    meta["thumbnail_url"],
                                    f"Preview of the {meta['provider']} image from {day_text}",
                                ))
                            else:
                                st.caption("No preview picture available")
                            st.markdown(f"**{day_text}**" + (f" · {phase} the disaster" if phase else ""))
                            badge_text, badge_color = duplicate_badge(result)
                            st.badge(badge_text, color=badge_color)
                            cloud = meta.get("cloud_cover")
                            facts = [meta["provider"], meta["sensor"]]
                            if isinstance(cloud, (int, float)):
                                facts.append(f"{cloud:.0f}% cloud")
                            facts.append(meta.get("stac_license_reference") or "License not stated")
                            st.caption(" · ".join(str(fact) for fact in facts if fact))

                            existing_link = (result or {}).get("link")
                            other_link = (result or {}).get("related_link")
                            if existing_link:
                                st.link_button("See it on OpenAerialMap", existing_link, width="stretch")
                            elif other_link:
                                st.link_button("See the other image", other_link, width="stretch")
                            st.link_button(
                                "Open upload form",
                                build_oam_prefill_url(
                                    title=build_oam_phase_title(
                                        meta["title"],
                                        item_url=meta.get("item_url"),
                                        source_url=meta.get("image_source_url"),
                                        phase=meta.get("phase"),
                                    ),
                                    source_url=meta["image_source_url"],
                                    provider=meta.get("provider") or None,
                                    platform=meta.get("platform") or None,
                                    sensor=meta.get("sensor") or None,
                                    license=meta.get("stac_license_reference") or None,
                                    acquisition_start=meta.get("raw_datetime") or None,
                                    acquisition_end=meta.get("raw_datetime") or None,
                                    external_id=meta.get("provider_item_id") or None,
                                    external_url=meta.get("item_url") or None,
                                ),
                                width="stretch",
                            )
                            with st.expander("Details"):
                                for label, value in (
                                    ("Title", meta["title"]),
                                    ("Taken", meta["date_start"]),
                                    ("Image file", meta["image_source_url"]),
                                    ("Source page", meta["item_url"]),
                                    ("Duplicate check", meta["oam_duplicate_status"]),
                                    ("Note", meta["oam_duplicate_note"]),
                                ):
                                    if value:
                                        st.caption(label)
                                        st.code(value, language=None, wrap_lines=True)

                    # One row at a time keeps the reading order correct on phones.
                    for row_start in range(0, len(shown_items), 3):
                        for column, meta in zip(st.columns(3), shown_items[row_start:row_start + 3]):
                            with column:
                                render_image_card(meta)

                    hidden_count = len(matching_items) - len(shown_items)
                    if hidden_count:
                        next_count = min(IMAGES_PER_PAGE, hidden_count)
                        if st.button(f"Show {next_count} more ({hidden_count} not shown yet)"):
                            st.session_state["visible_images"] = len(shown_items) + IMAGES_PER_PAGE
                            st.rerun()

                    csv_buffer = io.StringIO()
                    writer = csv.DictWriter(csv_buffer, fieldnames=OAM_FIELDNAMES, extrasaction="ignore")
                    writer.writeheader()
                    writer.writerows(display_oam_items)
                    st.download_button(
                        label="Download this list (CSV)",
                        data=csv_buffer.getvalue(),
                        file_name=f"{event_prefix}_audit_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv",
                        help="Use it as a checklist of the images you have uploaded.",
                    )
                else:
                    st.info("None of these results has an image file that OpenAerialMap can use.")

            with tab_tm:
                st.caption("Copy a link below to see these images behind your map while you edit.")

                mosaic_tab_all, mosaic_tab_pre, mosaic_tab_post = st.tabs([
                    f"All ({len(all_items)})",
                    f"Before ({len(pre_items)})",
                    f"After ({len(post_items)})",
                ])

                def render_instant_tms_workflow(items: list[dict], category_name: str):
                    if not items:
                        st.info("No images in this group.")
                        return

                    providers = {str(item.get("provider") or "").casefold() for item in items}
                    is_planet = all(is_planet_disaster_catalog_url(item.get("item_url", "")) for item in items)
                    is_vantor = providers == {"vantor"}
                    with st.expander("Use your own tile link", expanded=not (is_planet or is_vantor)):
                        custom_template = st.text_input(
                            f"Tile link for {category_name} images",
                            placeholder="https://tiles.example.org/{z}/{x}/{y}.png",
                            key=f"custom_tile_template_{category_name.lower()}",
                            help="A public HTTPS XYZ/TMS tile address that already serves the images. A catalog or GeoTIFF link does not work here.",
                        )

                    if is_planet:
                        st.info("Planet Disaster Data is licensed under CC-BY-NC-4.0 (non-commercial). Review the [Planet OpenStreetMap waiver](https://source.coop/planet/disasterdata#openstreetmap-waiver) and the source terms before use.")

                    if custom_template.strip():
                        try:
                            tm_url, josm_url = build_editor_tile_urls(custom_template)
                        except ValueError as exc:
                            st.error(str(exc))
                            return
                        st.caption("Using your custom tile service. The URL is passed through; selected STAC Item IDs are not added automatically.")
                    elif is_planet:
                        scene_ids = tuple(item["provider_item_id"] for item in items if item.get("provider_item_id"))
                        try:
                            available_ids = find_hot_collection_item_ids("planet-opendata", scene_ids, timeout=8)
                        except (ValueError, requests.RequestException):
                            st.warning("Could not check which of these images HOT's map service has. The links below may show gaps.")
                        else:
                            missing_ids = [scene_id for scene_id in scene_ids if scene_id not in available_ids]
                            items = [item for item in items if item.get("provider_item_id") in available_ids]
                            if missing_ids and not items:
                                st.warning("HOT's map service does not have these images yet, so there is no link to copy. If you have your own tile service, paste its link above.")
                                return
                            if missing_ids:
                                st.warning(f"HOT's map service has {len(items)} of these {len(scene_ids)} images. The links below show only those.")
                                with st.expander(f"Images HOT does not have yet ({len(missing_ids)})"):
                                    st.code("\n".join(missing_ids), language="text")
                        try:
                            tm_url, josm_url = build_hot_mosaic_tile_urls("planet-opendata", items, tile_host="tiles.imagery.hotosm.org")
                        except ValueError as exc:
                            st.warning(str(exc))
                            return
                    elif is_vantor:
                        try:
                            tm_url, josm_url = build_hot_mosaic_tile_urls("vantor-opendata", items, nodata="0")
                        except ValueError as exc:
                            st.warning(str(exc))
                            return
                        st.caption("Using the verified HOT Vantor collection endpoint for these scenes.")
                    else:
                        st.info("No verified HOT tile endpoint is known for this source. Paste a compatible public XYZ/TMS URL template above. A public STAC or COG URL cannot be used directly as a tile template.")
                        return

                    longest_url = max(len(tm_url), len(josm_url))
                    if is_long_tile_url(tm_url) or is_long_tile_url(josm_url):
                        if custom_template.strip():
                            long_url_hint = (
                                "Use a shorter tile URL template if your editor or server rejects it. "
                                "This is a precaution; your tile server's URL-length limit has not been confirmed."
                            )
                        else:
                            long_url_hint = (
                                "Use the Before or After tab, or filter by area, to get a shorter link. "
                                "This is a precaution; HOT's published URL-length limit has not been confirmed."
                            )
                        st.warning(
                            f"This tile URL is long ({longest_url:,} characters). "
                            f"Some clients or servers may reject long URLs. {long_url_hint}"
                        )

                    st.markdown("**1. For Tasking Manager & iD Editor:**")
                    st.caption("Copy this XYZ URL and paste it into the editor's custom imagery field or the Tasking Manager imagery configuration.")
                    st.code(tm_url, language="text")

                    st.markdown("**2. For JOSM Desktop Software:**")
                    st.caption("Go to Imagery > Imagery Preferences > + TMS, and paste this URL.")
                    st.code(josm_url, language="text")

                    if not custom_template.strip() and (is_planet or is_vantor):
                        ids = [item["provider_item_id"] for item in items if item.get("provider_item_id")]
                        with st.expander("Advanced: View the exact image IDs in this layer"):
                            st.markdown("The images will render in this exact order (top ID renders in front).")
                            for idx, img_id in enumerate(ids, 1):
                                st.markdown(f"`{idx}. {img_id}`")

                with mosaic_tab_pre:
                    render_instant_tms_workflow(pre_items, "before")
                with mosaic_tab_post:
                    render_instant_tms_workflow(post_items, "after")
                with mosaic_tab_all:
                    render_instant_tms_workflow(all_items, "all")

            with tab_adv:
                st.caption("Source pages for every image found, for developers.")
                for idx, link in enumerate(all_links, 1):
                    st.markdown(f"{idx}. [{link}]({link})")

        elif crawl_url:
            st.info("No images found at this link. Check it, or try another one.")