"""The page on GitHub Pages (web/find.js) and the Streamlit app (app.py) must give the same answers."""
import ast
import csv
import io
import itertools
import json
import math
import ntpath
import re
import shutil
import subprocess
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock
from urllib import parse
from xml.etree import ElementTree

try:
    import shapely.geometry as shapely
except ImportError:  # The quick test job has no shapely. The job with all packages compares the areas.
    shapely = None

ROOT = Path(__file__).resolve().parents[1]
DOCS = json.loads((ROOT / "tests/web/real.json").read_text(encoding="utf-8"))
PLANET = "https://data.source.coop/planet/disasterdata/catalog.json"
VANTOR = "https://vantor-opendata.s3.amazonaws.com/events/catalog.json"
BOXES = [[39.2, -6.88, 39.26, -6.8], [39.21, -6.87, 39.25, -6.81], [120.62, -8.95, 120.83, -8.24], [120.7, -8.5, 120.9, -8.0], [0, 0, 1, 1]]
SAME = [39.206, -6.873, 39.252, -6.815]
LINKS = [
    "https://browser.example.org/#/external/data.source.coop/planet/disasterdata/hurricane-melissa-2025/catalog.json",
    "https://browser.example.org/external/vantor-opendata.s3.amazonaws.com/events/A-2026/collection.json?x=1",
    "https://api.example.org/collections/a/items?limit=5&key=x", "https://source.coop/planet/disasterdata/hurricane-melissa-2025", "https://source.coop/planet/disasterdata/", PLANET,
]


def oam(id="abc", bbox=SAME, collection="openaerialmap", source=None, **properties):
    return {"id": id, "bbox": bbox, "collection": collection, "properties": properties, "links": [{"rel": "derived_from", "href": source}] if source else []}


OAM = [
    [], [oam(**{"oam:external_id": "20261216_085605_80_3013"})], [oam(id="20261216_085605_80_3013", bbox=[0, 0, 1, 1])],
    [oam(datetime="2026-12-16T00:00:00Z")], [oam(datetime="2026-12-17T00:00:00Z")], [oam()], [oam(bbox=[39.2, -6.9, 39.5, -6.5])],
    [oam(start_datetime="2026-12-15T00:00:00Z", end_datetime="2026-12-17T00:00:00Z", datetime=None)],
    [oam(), oam(id="20261216_085605_80_3013", collection="planet-opendata")], [oam(bbox=[0, 0, 1, 1], collection="planet-opendata", source="https://a.org/other.json")],
]


def feature(id, self_link=True, **more):
    return {"type": "Feature", "id": id, "bbox": [0, 0, 1, 1], "properties": {"datetime": "2026-01-02T00:00:00Z"}, "assets": {"visual": {"href": f"https://a.org/{id}.tif", "type": "image/tiff; application=geotiff"}},
            "links": [{"rel": "self", "href": f"https://a.org/items/{id}"}] if self_link else [], **more}


API = "https://a.org/v1/"
SEARCHES = [
    {"url": API, "root": {"links": [{"rel": "search", "href": "search", "method": "POST"}, {"rel": "search", "href": "search"}]}, "filters": {"area": " 106.6, -6.5,107.1,-6.0", "dates": "2026-01-01T00:00:00Z/..", "collections": "a, b,,c"},
     "page": {"type": "FeatureCollection", "features": [feature("a"), feature("b", assets={"data": {"href": "s3://bucket/b.tif"}}), feature("a")]}},
    {"url": API, "root": {"links": [{"rel": "search", "href": "https://b.org/search", "method": "get"}]}, "filters": {"area": "1,2,3"}, "page": feature("c")},
    {"url": API, "root": {"links": [{"rel": "search", "href": "http://a.org/search"}, {"rel": "search"}]}, "filters": {"area": "10,5,20,1"}, "page": {"type": "FeatureCollection", "license": "CC-BY-4.0", "features": [feature("d", assets={})]}},
    {"url": API, "root": {"links": []}, "filters": {"area": "1,2,x,4"}, "page": {"type": "FeatureCollection", "features": []}},
    {"url": API, "root": {}, "filters": {"area": "-200,2,3,4"}, "page": {"type": "FeatureCollection", "features": []}},
    {"url": API, "root": {}, "filters": {"address": "http://a.org/search"}, "page": {"type": "FeatureCollection", "features": []}},
]
REGISTRY = [{"title": t, "url": u, "summary": "Floods and fires" if t == "B" else None, "access": a, "isPrivate": p, "isApi": t == "B", "updated": "2026-01-01"} for t, u, a, p in (
    ("b2", "https://b2.org", "public", False), ("B", "https://b.org", "public", False), ("closed", "https://c.org", "protected", False), ("private", "https://p.org", "public", True),
    ("no lock", "http://n.org", "public", False), ("", "https://e.org", "public", False), ("a", "https://a.org", "public", False))] + [None, "x"]
FOLDERS = ["http://st-vvhr-opendata.s3-website.us-west-2.amazonaws.com/#prefix=disasters%2FFlood%20in%20Nepal%20(1052)%2C%202026%2F", "https://b.s3-website-eu-west-1.amazonaws.com", "http://b.s3-website.eu-west-1.amazonaws.com/#other=1",
           "https://b.s3.eu-west-1.amazonaws.com/", "http://b.s3-website.eu-west-1.amazonaws.com/index.html#prefix=a", "example.org", ""]
FILES = [{"key": k, "size": z} for k, z in (("a/It's (1) é&b.TIF", 5), ("a/MASKS/m.tif", 2048), ("a/lineage/l.tiff", 3 * 1024**3), ("a/b.zip", None), ("a/c.tif.aux.xml", 1023), ("d.tiff", 7 * 1024**4))]
PATHS = [(r"D:\maps\village one.tif", r"D:\maps\new.tif", "4326"), ("\"C:\\it's\\a.b.TIF\"", r"C:\it's\A.B.tif", ""), (r"D:/x/../y/a.tif", r"d:\y\.\A.TIF", ""), (r"\\server\share\a.tif", r"\\server\share\b.tif", "32748"),
         ("a.tif", r"D:\b.tif", ""), ("", "", ""), (r"D:\a.tif", r"D:\b.tif", "EPSG:4326"), (r"D:\a.tif", "b.tif", "4326"), (r"D:\folder.x\noending", r"D:\b.tif", "")]
TEMPLATES = ["https://t.org/{z}/{x}/{y}.png", " https://t.org/{zoom}/{x}/{y}?a=1 ", "http://t.org/{z}/{x}/{y}", "https://t.org/{z}/{x}", "https://t.org/{z}/{x}/{y}/{x}", "https://{s}.t.org/{z}/{x}/{y}", "https://u:p@t.org/{z}/{x}/{y}",
             "https://t.org/{z}/{zoom}/{x}/{y}", "https://t.org/a b/{z}/{x}/{y}", "", "t.org/{z}/{x}/{y}"]


def reports():
    """Many reports: every mix of file type, bands, colors, position, size and type of image."""
    rgb, path = ["Red", "Green", "Blue"], r"D:\maps\a.tif"
    for driver, crs, (kind, colors), place, bytes_, product in itertools.product(
        ("GTiff", "PNG"), (None, {"wkt": "x"}, {"id": {"code": 4326}}),
        (("Byte", rgb), ("Byte", [*rgb, "Alpha"]), ("Byte", [*rgb, "Undefined"]), ("Byte", ["Gray", "Undefined", "Undefined"]), ("UInt16", rgb), ("Float32", ["Gray"]), ("Byte", ["Palette"]), ("Other", ["Gray", "Gray"])),
        ([1, 0.1, 0, 5, 0, -0.1], [0, 1, 0, 0, 0, 1], [0, 0, 0, 0, 0, 0], None), (None, 1000, 95 * 1024**3, 100 * 1024**3, 101 * 1024**3), ("visual", "multispectral", "elevation")):
        big = 300_000 if bytes_ == 1000 else 1000
        yield {"type": product, "bytes": bytes_, "path": path if driver == "GTiff" else r"D:\other.tif", "info": {
            "driverShortName": driver, "coordinateSystem": crs, "geoTransform": place, "size": [big, big], "wgs84Extent": {"coordinates": [[1]]} if crs else None, "metadata": {"IMAGE_STRUCTURE": {"LAYOUT": "COG"} if big > 1000 else {}},
            **({"files": ["d:/maps/x/../A.tif"]} if place else {"files": ["a.tif"]}), "bands": [{"band": i + 1, "type": kind, "colorInterpretation": c, "overviews": [1] if big > 1000 else []} for i, c in enumerate(colors)]}}


REPORTS = list(reports())


def load_app():
    """The functions of app.py, without starting Streamlit."""
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) or isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id.lstrip("_").isupper()]
    for node in keep:
        if isinstance(node, ast.FunctionDef):
            node.decorator_list = []
    names = {"re": re, "json": json, "io": io, "csv": csv, "math": math, "ntpath": ntpath, "ET": ElementTree, "Any": Any, "date": date, "datetime": datetime, "timezone": timezone, "st": mock.Mock(),
             "requests": mock.Mock(), **{n: getattr(parse, n) for n in ("urlparse", "unquote", "urljoin", "quote", "urlencode", "urlsplit", "urlunsplit", "parse_qsl")}}
    if shapely:
        names |= {"box": shapely.box, "shape": shapely.shape}
    exec(compile(ast.Module(body=keep, type_ignores=[]), "app.py", "exec"), names)
    names["fetch_json"] = lambda url, failures=None, **_: DOCS.get(url)
    return names


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class SameAnswersTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = load_app()
        zip_key = cls.app["SPACE_EYE_VERIFIED_ARCHIVE_KEY"]
        run = subprocess.run(["node", str(ROOT / "tests/web/answers.mjs")], input=json.dumps({"docs": DOCS, "boxes": BOXES, "oam": OAM, "links": LINKS, "searches": SEARCHES, "registry": REGISTRY, "folders": FOLDERS, "files": FILES, "paths": PATHS, "reports": REPORTS, "templates": TEMPLATES, "zipKey": zip_key}), capture_output=True, text=True, encoding="utf-8")
        if run.returncode:
            raise AssertionError(run.stderr)
        cls.web = json.loads(run.stdout)
        cls.images = []
        for url in DOCS:
            if re.search(r"-2026(-12-15)?/(catalog|collection)\.json$", url):
                cls.images += cls.app["run_crawl"](url)[2]

    def test_events(self):
        app = self.app
        self.assertEqual(self.web["events"], app["build_disaster_event_list"]({
            "Planet": app["parse_planet_disaster_events"](PLANET, DOCS[PLANET]), "Vantor": app["parse_vantor_open_data_events"](VANTOR, DOCS[VANTOR])}))

    def test_images_and_links(self):
        self.assertEqual(len(self.web["images"]), len(self.images))
        for web, meta in zip(self.web["images"], self.images):
            for ours, theirs in {"url": "item_url", "file": "image_source_url", "title": "title", "sensor": "sensor", "provider": "provider", "preview": "thumbnail_url", "id": "provider_item_id",
                                 "datetime": "raw_datetime", "cloud": "cloud_cover", "license": "stac_license_reference", "bbox": "bbox", "geometry": "geometry"}.items():
                self.assertEqual(web[ours], meta[theirs], ours)
            title = self.app["build_oam_phase_title"](meta["title"], item_url=meta["item_url"], source_url=meta["image_source_url"], phase=meta["phase"])
            self.assertEqual(web["upload"], self.app["build_oam_prefill_url"](
                title=title, source_url=meta["image_source_url"], provider=meta["provider"], platform=meta["platform"], sensor=meta["sensor"], license=meta["stac_license_reference"],
                acquisition_start=meta["raw_datetime"], acquisition_end=meta["raw_datetime"], external_id=meta["provider_item_id"], external_url=meta["item_url"]))
            self.assertEqual(web["phase"] or "OTHER", self.app["get_item_phase"](meta))
            planet = "planet" in meta["item_url"]
            tiles = self.app["build_hot_mosaic_tile_urls"]("planet-opendata" if planet else "vantor-opendata", [meta, meta], **({"tile_host": "tiles.imagery.hotosm.org"} if planet else {"nodata": "0"}))
            self.assertEqual((web["map"]["web"], web["map"]["josm"]), tiles)

    def test_pasted_links(self):
        self.assertEqual(self.web["links"], [self.app["normalize_planet_disaster_browser_url"](self.app["extract_real_stac_url"](link)) for link in LINKS])

    def or_refused(self, name, *args, **options):
        try:
            return self.app[name](*args, **options)
        except ValueError:
            return "refused"

    def test_catalog_search(self):
        for case, web in zip(SEARCHES, self.web["searches"]):
            with self.subTest(case["filters"]):
                address = self.or_refused("find_stac_search_endpoint", case["url"], case["root"])
                self.assertEqual(web["address"], None if address == "refused" else address)
                filters = case["filters"]
                url = self.or_refused("build_stac_search_url", filters.get("address", "https://a.org/search?token=x"), filters.get("area", ""), filters.get("dates", ""), filters.get("collections", ""))
                self.assertEqual(web["url"], url)
                with mock.patch.dict(self.app, {"fetch_json": lambda url, failures=None, page=case["page"], **_: page}):
                    images = self.app["run_crawl"]("https://a.org/search")[2]
                keys = {"url": "item_url", "file": "image_source_url", "id": "provider_item_id", "license": "stac_license_reference"}
                self.assertEqual([[i[k] or "" for k in keys] for i in web["images"]], [[i[k] for k in keys.values()] for i in images])

    def test_list_of_catalogs(self):
        app = self.app["parse_stac_catalog_registry"](REGISTRY)
        self.assertEqual([(c["title"], c["url"], c["summary"], c["searchable"]) for c in self.web["registry"]], [(c["title"], c["url"], c["summary"], c["is_api"]) for c in app])
        self.assertEqual(self.web["matching"], [c["url"] for c in self.app["filter_public_stac_catalogs"](app, "FLOOD")])

    def test_folders(self):
        for link, web in zip(FOLDERS, self.web["folders"]):
            app = self.app["parse_s3_browser_url"](link)
            self.assertEqual((web["bucket"], web["region"], web["prefix"]) if web else (None, None, None), app, link)
        files, web = [{"key": f["key"], "size_bytes": f["size"]} for f in FILES], self.web["files"]
        self.assertEqual(web["images"], [f["key"] for f in self.app["filter_tiff_objects"](files)])
        self.assertEqual(web["all"], [f["key"] for f in self.app["filter_tiff_objects"](files, False)])
        self.assertEqual(web["urls"], [self.app["public_s3_object_url"]("b", "r", f["key"]) for f in FILES])
        self.assertEqual(web["sizes"], [self.app["format_bytes"](f["size"]) or "Size unknown" for f in FILES])
        for bucket, links in zip(("st-vvhr-opendata", "other"), web["uploads"]):
            for f, link in zip(FILES, links):
                self.assertEqual(link, self.app["public_s3_oam_prefill"](bucket=bucket, key=f["key"], object_url=self.app["public_s3_object_url"](bucket, "r", f["key"]), source_browser_url="http://page/"))
        self.assertEqual(self.web["zip"], self.app["build_remote_vsizip_path"]("https://b/a.zip", self.app["SPACE_EYE_VERIFIED_ARCHIVE_MEMBER"]))
        self.assertNotIn("SpaceEye", "".join(web["uploads"][1]))

    def test_commands_for_a_local_file(self):
        for (path, output, epsg), (command, copy, _name) in zip(PATHS, self.web["paths"]):
            with self.subTest(path):
                app = self.or_refused("build_osgeo4w_commands", path)
                self.assertEqual(command, app if app == "refused" else app["run_all"])
                self.assertEqual(copy, self.or_refused("build_oam_tiff_copy_command", path, output, epsg))
        self.assertEqual([self.web["paths"][i][2] for i in (0, 1, 8)], [r"D:\maps\village one_oam_ready.tif", r"C:\it's\a.b_oam_ready.tif", r"D:\folder.x\noending_oam_ready.tif"])

    def test_check_of_a_local_file(self):
        for case, web in zip(REPORTS, self.web["reports"], strict=True):
            app, info = self.app["validate_local_oam_raster"](case["info"], case["type"], case["bytes"]), case["info"]
            expected = {"guess": self.app["suggest_oam_product_type"](info), "opened": app["decodedBytes"], "same": self.app["gdal_report_matches_path"](info, case["path"]), "place": self.app["has_usable_geotransform"](info),
                        "status": app["status"], "checks": [c["status"] for c in app["checks"]]}
            self.assertEqual(web, expected, case)

    def test_own_map_service(self):
        for template, web in zip(TEMPLATES, self.web["templates"]):
            app = self.or_refused("build_editor_tile_urls", template)
            self.assertEqual(web, app if app == "refused" else list(app), template)

    @unittest.skipUnless(shapely, "shapely is not installed")
    def test_areas(self):
        for web, meta in zip(self.web["overlaps"], self.images):
            for ours, other in zip(web, BOXES):
                self.assertAlmostEqual(ours, self.app["calculate_exact_iou"](meta["geometry"], other), places=9)

    @unittest.skipUnless(shapely, "shapely is not installed")
    def test_duplicates(self):
        for web, features in zip(self.web["oam"], OAM):
            answers = [mock.Mock(status_code=404), mock.Mock(status_code=200, json=lambda f=features: {"features": f, "links": []})]
            with mock.patch.dict(self.app, {"requests": mock.Mock(get=mock.Mock(side_effect=answers))}):
                app = self.app["check_oam_duplicate"](self.images[0])
            with self.subTest(app=app["status_str"], note=app.get("note")):
                self.assertIsNone(app["error"])
                self.assertEqual(web["state"] in ("found", "maybe"), app["exists"])
                self.assertEqual(web["state"] == "maybe", "unknown" in app["status_str"])
                self.assertEqual(web["state"] == "otherday", bool(app.get("note")))
                self.assertEqual(web.get("link", ""), app["link"] or app.get("related_link", ""))


if __name__ == "__main__":
    unittest.main()
