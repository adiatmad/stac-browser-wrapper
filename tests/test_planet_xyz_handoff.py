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
        "find_hot_collection_item_ids",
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
            "planet-opendata", items, tile_host="tiles.imagery.hotosm.org"
        )

        self.assertEqual(
            tm_url,
            "https://tiles.imagery.hotosm.org/raster/collections/planet-opendata/"
            "tiles/WebMercatorQuad/{z}/{x}/{y}?"
            "ids=20261214_054027_20_300b,20261214_054030_10_300b&assets=visual",
        )
        self.assertTrue(josm_url.startswith("tms:https://tiles.imagery.hotosm.org/"))
        self.assertIn("/planet-opendata/tiles/WebMercatorQuad/{zoom}/{x}/{y}?", josm_url)
        self.assertIn("&assets=visual", josm_url)
        self.assertNotIn("nodata=", tm_url)
        self.assertNotIn("nodata=", josm_url)

    def test_vantor_mosaic_keeps_existing_nodata_behavior(self):
        items = [{"provider_item_id": "B110001101732410"}]
        tm_url, josm_url = self.helpers["build_hot_mosaic_tile_urls"](
            "vantor-opendata", items, nodata="0"
        )

        self.assertIn("https://api.imagery.hotosm.org/raster/collections/vantor-opendata/tiles/WebMercatorQuad/{z}/{x}/{y}?", tm_url)
        self.assertTrue(tm_url.endswith("ids=B110001101732410&assets=visual&nodata=0"))
        self.assertTrue(josm_url.endswith("ids=B110001101732410&assets=visual&nodata=0"))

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

    def test_hot_collection_search_returns_only_indexed_ids(self):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"features": [{"id": "scene-1"}, {"id": "scene-3"}]}

        calls = []
        def fake_get(url, *, params, timeout):
            calls.append((url, params, timeout))
            return Response()

        namespace = self.helpers
        namespace["requests"] = type("Requests", (), {"get": staticmethod(fake_get)})
        found = namespace["find_hot_collection_item_ids"](
            "planet-opendata",
            [{"provider_item_id": "scene-1"}, {"provider_item_id": "scene-2"}, {"provider_item_id": "scene-3"}],
        )
        self.assertEqual(found, {"scene-1", "scene-3"})
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][0], "https://api.imagery.hotosm.org/stac/search")
        self.assertEqual(calls[0][1], {
            "collections": "planet-opendata",
            "ids": "scene-1,scene-2,scene-3",
            "limit": 3,
        })
        self.assertEqual(calls[0][2], 20)

    def test_hot_collection_search_batches_large_selections(self):
        calls = []
        class Response:
            def __init__(self, ids):
                self.ids = ids
            def raise_for_status(self):
                return None
            def json(self):
                return {"features": [{"id": item_id} for item_id in self.ids]}
        def fake_get(url, *, params, timeout):
            ids = params["ids"].split(",")
            calls.append(ids)
            return Response(ids)
        self.helpers["requests"] = type("Requests", (), {"get": staticmethod(fake_get)})
        items = [{"provider_item_id": f"scene-{i}"} for i in range(45)]
        found = self.helpers["find_hot_collection_item_ids"]("planet-opendata", items)
        self.assertEqual(len(found), 45)
        self.assertEqual([len(batch) for batch in calls], [40, 5])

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
        self.assertIn('find_hot_collection_item_ids("planet-opendata", items)', source)
        self.assertIn('No built-in XYZ/TMS URL was generated.', source)
        self.assertIn('build_hot_mosaic_tile_urls("planet-opendata", items, tile_host="tiles.imagery.hotosm.org")', source)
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
