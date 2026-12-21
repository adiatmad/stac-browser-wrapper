import ast
from pathlib import Path
import re
import unittest
from urllib.parse import quote, urlsplit


ROOT = Path(__file__).resolve().parents[1]


def load_app_helpers():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(source, filename="app.py")
    wanted = {
        "build_hot_mosaic_tile_urls",
        "is_long_tile_url",
        "is_planet_disaster_catalog_url",
    }
    nodes = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    constants = [
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name)
            and target.id == "TILE_URL_WARNING_THRESHOLD"
            for target in node.targets
        )
    ]
    namespace = {"re": re, "quote": quote, "urlsplit": urlsplit}
    exec(compile(ast.Module(body=constants + nodes, type_ignores=[]), "app.py", "exec"), namespace)
    return namespace


class PlanetXYZHandoffTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helpers = load_app_helpers()

    def test_planet_mosaic_urls_use_visual_asset_without_nodata_override(self):
        items = [
            {"provider_item_id": "20261214_054027_20_300b"},
            {"provider_item_id": "20261214_054030_10_300b"},
        ]
        tm_url, josm_url = self.helpers["build_hot_mosaic_tile_urls"](
            "planet-opendata", items
        )

        self.assertEqual(
            tm_url,
            "https://api.imagery.hotosm.org/raster/collections/planet-opendata/"
            "tiles/WebMercatorQuad/{z}/{x}/{y}?"
            "ids=20261214_054027_20_300b,20261214_054030_10_300b&assets=visual",
        )
        self.assertTrue(josm_url.startswith("tms:https://api.imagery.hotosm.org/"))
        self.assertIn("/planet-opendata/tiles/WebMercatorQuad/{zoom}/{x}/{y}?", josm_url)
        self.assertIn("&assets=visual", josm_url)
        self.assertNotIn("nodata=", tm_url)
        self.assertNotIn("nodata=", josm_url)

    def test_josm_tms_template_keeps_webmercatorquad_y_coordinate(self):
        items = [{"provider_item_id": "scene-1"}]
        _, josm_url = self.helpers["build_hot_mosaic_tile_urls"](
            "planet-opendata", items
        )
        self.assertIn("/{zoom}/{x}/{y}?", josm_url)
        self.assertNotIn("/{zoom}/{x}/{-y}?", josm_url)
        self.assertNotIn("/{zoom}/{x}/{y}?", josm_url)

    def test_vantor_mosaic_keeps_existing_nodata_behavior(self):
        items = [{"provider_item_id": "B110001101732410"}]
        tm_url, josm_url = self.helpers["build_hot_mosaic_tile_urls"](
            "vantor-opendata", items, nodata="0"
        )

        self.assertIn("/vantor-opendata/tiles/WebMercatorQuad/{z}/{x}/{y}?", tm_url)
        self.assertTrue(tm_url.endswith("ids=B110001101732410&assets=visual&nodata=0"))
        self.assertTrue(josm_url.endswith("ids=B110001101732410&assets=visual&nodata=0"))
        self.assertIn("/{zoom}/{x}/{y}?", josm_url)
        self.assertNotIn("/{zoom}/{x}/{-y}?", josm_url)

    def test_builder_rejects_missing_item_ids(self):
        with self.assertRaisesRegex(ValueError, "STAC Item IDs"):
            self.helpers["build_hot_mosaic_tile_urls"](
                "planet-opendata", [{"provider_item_id": ""}]
            )

    def test_builder_rejects_invalid_collection_id(self):
        with self.assertRaisesRegex(ValueError, "collection ID"):
            self.helpers["build_hot_mosaic_tile_urls"](
                "../planet-opendata", [{"provider_item_id": "scene-1"}]
            )

    def test_planet_detection_uses_source_item_url(self):
        is_planet = self.helpers["is_planet_disaster_catalog_url"]
        self.assertTrue(
            is_planet(
                "https://data.source.coop/planet/disasterdata/event/items/scene-1.json"
            )
        )
        self.assertFalse(
            is_planet("https://example.org/planet/disasterdata/event/items/scene-1.json")
        )
        self.assertFalse(
            is_planet("http://data.source.coop/planet/disasterdata/event/items/scene-1.json")
        )

    def test_ui_routes_planet_scenes_and_displays_license_and_url_warning(self):
        source = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn(
            'is_planet = all(is_planet_disaster_catalog_url(item.get("item_url", "")) for item in items)',
            source,
        )
        self.assertIn('build_hot_mosaic_tile_urls("planet-opendata", items)', source)
        self.assertIn("Planet Disaster Data is licensed under CC-BY-NC-4.0", source)
        self.assertIn("if is_long_tile_url(tm_url) or is_long_tile_url(josm_url):", source)
        self.assertIn("HOT's published URL-length limit has not been confirmed.", source)

    def test_long_url_threshold_is_advisory_and_inclusive(self):
        is_long = self.helpers["is_long_tile_url"]
        self.assertFalse(is_long("x" * 6999))
        self.assertTrue(is_long("x" * 7000))
        self.assertTrue(is_long("x" * 7001))


if __name__ == "__main__":
    unittest.main()
