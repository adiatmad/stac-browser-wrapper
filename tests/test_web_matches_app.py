"""The page on GitHub Pages (web/find.js) and the Streamlit app (app.py) must give the same answers."""
import ast
import csv
import io
import json
import math
import re
import shutil
import subprocess
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from unittest import mock
from urllib import parse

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
    "https://source.coop/planet/disasterdata/hurricane-melissa-2025", "https://source.coop/planet/disasterdata/", PLANET,
]


def oam(id="abc", bbox=SAME, **properties):
    return {"id": id, "bbox": bbox, "properties": properties}


OAM = [
    [], [oam(**{"oam:external_id": "20261216_085605_80_3013"})], [oam(id="20261216_085605_80_3013", bbox=[0, 0, 1, 1])],
    [oam(datetime="2026-12-16T00:00:00Z")], [oam(datetime="2026-12-17T00:00:00Z")], [oam()], [oam(bbox=[39.2, -6.9, 39.5, -6.5])],
    [oam(start_datetime="2026-12-15T00:00:00Z", end_datetime="2026-12-17T00:00:00Z", datetime=None)],
]


def load_app():
    """The functions of app.py, without starting Streamlit."""
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) or isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id.lstrip("_").isupper()]
    for node in keep:
        if isinstance(node, ast.FunctionDef):
            node.decorator_list = []
    names = {"re": re, "json": json, "io": io, "csv": csv, "math": math, "Any": Any, "date": date, "datetime": datetime, "timezone": timezone, "st": mock.Mock(),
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
        run = subprocess.run(["node", str(ROOT / "tests/web/answers.mjs")], input=json.dumps({"docs": DOCS, "boxes": BOXES, "oam": OAM, "links": LINKS}), capture_output=True, text=True, encoding="utf-8")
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
