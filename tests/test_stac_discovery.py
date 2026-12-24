from pathlib import Path
import ast
import math
import re
import unittest
import time
import requests
from unittest.mock import patch
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit


ROOT = Path(__file__).resolve().parents[1]


def load_helpers():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(source, filename="app.py")
    wanted = {
        "parse_stac_catalog_registry",
        "filter_public_stac_catalogs",
        "find_stac_search_endpoint",
        "build_stac_search_url",
        "find_stac_thumbnail_url",
        "format_datetime_display",
        "guess_provider_name",
        "extract_oam_metadata",
        "resolve_relative_url",
        "is_planet_disaster_catalog_url",
        "is_planet_disaster_root_url",
        "is_vantor_open_data_catalog_url",
        "is_vantor_open_data_root_url",
        "parse_vantor_open_data_events",
        "build_oam_prefill_url",
        "get_url_event_phase",
        "build_oam_phase_title",
        "get_item_phase",
        "normalize_planet_disaster_browser_url",
        "build_editor_tile_urls",
        "parse_planet_disaster_events",
        "load_planet_disaster_events",
        "parse_planet_disaster_directory_events",
        "merge_planet_disaster_events",
        "merge_stac_metadata_context",
        "generate_tiff_url_from_stac",
        "crawl_stac",
        "fetch_json",
    }
    body = [
        node for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in wanted
    ]
    namespace = {
        "Any": object,
        "math": math,
        "datetime": __import__("datetime").datetime,
        "PLANET_DISASTER_LICENSE": "CC-BY-NC-4.0",
        "PLANET_DISASTER_PROVIDER": "Planet Labs PBC",
        "VANTOR_OPEN_DATA_CATALOG_URL": "https://vantor-opendata.s3.amazonaws.com/events/catalog.json",
        "VANTOR_OPEN_DATA_LICENSE": "CC-BY-NC-4.0",
        "VANTOR_OPEN_DATA_PROVIDER": "Vantor",
        "OAM_UPLOAD_URL": "https://upload.imagery.hotosm.org/",
        "quote": quote,
        "urlsplit": urlsplit,
        "PLANET_DISASTER_CATALOG_URL": "https://data.source.coop/planet/disasterdata/catalog.json",
        "urlparse": __import__("urllib.parse", fromlist=["urlparse"]).urlparse,
        "urlunsplit": urlunsplit,
        "parse_qsl": parse_qsl,
        "urlencode": urlencode,
        "urljoin": urljoin,
        "re": re,
        "fetch_json": lambda *_args, **_kwargs: None,
        "requests": requests,
        "time": time,
        "process_item_data": lambda *_: None,
        "st": type("FakeStreamlit", (), {
            "warning": staticmethod(lambda *_: None),
            "cache_data": staticmethod(lambda **_kwargs: lambda function: function),
        }),
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), "app.py", "exec"), namespace)
    return namespace


class STACDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helpers = load_helpers()
        cls.fetch_json = cls.helpers["fetch_json"]

    def test_oam_prefill_title_uses_event_phase_from_item_or_source_url(self):
        title = "Dar es Salaam flood imagery"
        build_title = self.helpers["build_oam_phase_title"]

        self.assertEqual(
            build_title(title, item_url="https://data.source.coop/planet/event/post-event/items/scene-1.json"),
            "[POST] Dar es Salaam flood imagery",
        )
        self.assertEqual(
            build_title(title, source_url="https://data.source.coop/planet/event/pre-event/scene.tif"),
            "[PRE] Dar es Salaam flood imagery",
        )
        self.assertEqual(
            build_title("[PRE] " + title, item_url="https://data.source.coop/planet/event/post-event/items/scene-1.json"),
            "[POST] Dar es Salaam flood imagery",
        )
        self.assertEqual(
            build_title(title, item_url="https://example.org/imagery/scene.tif"),
            title,
        )

    def test_the_list_and_the_upload_title_agree_on_before_and_after(self):
        phase_of, build_title = self.helpers["get_item_phase"], self.helpers["build_oam_phase_title"]
        for title in ("Preston floods", "Preliminary mosaic", "Post Falls, Idaho", "Postojna landslide"):
            self.assertEqual(phase_of({"title": title, "phase": ""}), "OTHER", title)
        self.assertEqual(phase_of({"title": "[PRE] WorldView image"}), "PRE")
        for entry in ({"title": "Scene 1", "phase": "PRE", "item_url": "https://example.org/event/post-event/items/1.json"},
                      {"title": "Scene 1", "phase": "", "image_source_url": "https://example.org/event/pre-event/1.tif"}):
            title = build_title(entry["title"], item_url=entry.get("item_url"), source_url=entry.get("image_source_url"), phase=entry["phase"])
            self.assertIn(f"[{phase_of(entry)}]", title)

    def test_fetch_json_retries_read_timeouts_before_succeeding(self):
        fetch = self.__class__.fetch_json
        calls = []

        class Response:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"type": "Catalog", "id": "event"}

        def fake_get(url, timeout):
            calls.append((url, timeout))
            if len(calls) < 2:
                raise requests.exceptions.ReadTimeout("slow object store")
            return Response()

        failures = []
        with patch.object(requests, "get", side_effect=fake_get), patch.object(time, "sleep"):
            result = fetch(
                "https://data.source.coop/planet/disasterdata/event/catalog.json",
                failures=failures,
            )

        self.assertEqual(result["id"], "event")
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(call[1] == (5, 20) for call in calls))
        self.assertEqual(failures, [])

    def test_fetch_json_records_exhausted_failures_without_streamlit_warning(self):
        fetch = self.__class__.fetch_json
        failures = []

        with patch.object(
            requests, "get", side_effect=requests.exceptions.ReadTimeout("still slow")
        ) as get_mock, patch.object(time, "sleep"):
            result = fetch(
                "https://data.source.coop/planet/disasterdata/event/items/scene.json",
                failures=failures,
            )

        self.assertIsNone(result)
        self.assertEqual(get_mock.call_count, 2)
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]["attempts"], 2)
        self.assertIn("still slow", failures[0]["error"])

    def test_registry_keeps_only_public_https_records(self):
        records = [
            {"title": "Public API", "url": "https://example.org/stac", "access": "public", "isPrivate": False, "isApi": True},
            {"title": "Protected", "url": "https://private.example.org", "access": "protected", "isPrivate": True},
            {"title": "Private flag mismatch", "url": "https://hidden.example.org", "access": "public", "isPrivate": True},
            {"title": "HTTP endpoint", "url": "http://insecure.example.org", "access": "public", "isPrivate": False},
            {"title": "Missing URL", "access": "public", "isPrivate": False},
        ]
        result = self.helpers["parse_stac_catalog_registry"](records)
        self.assertEqual([item["title"] for item in result], ["Public API"])
        self.assertTrue(result[0]["is_api"])

    def test_registry_rejects_non_list_payload(self):
        with self.assertRaisesRegex(ValueError, "JSON list"):
            self.helpers["parse_stac_catalog_registry"]({"catalogs": []})
        malformed_url = [{"title": "Bad", "url": "https://[invalid", "access": "public", "isPrivate": False}]
        self.assertEqual(self.helpers["parse_stac_catalog_registry"](malformed_url), [])

    def test_catalog_filter_searches_title_and_summary_case_insensitively(self):
        records = [
            {"title": "Copernicus", "summary": "Satellite imagery"},
            {"title": "Local data", "summary": "Sentinel and Landsat coverage"},
        ]
        result = self.helpers["filter_public_stac_catalogs"](records, "sentinel")
        self.assertEqual([item["title"] for item in result], ["Local data"])

    def test_search_endpoint_uses_advertised_get_link(self):
        root = {
            "links": [
                {"rel": "search", "href": "/search", "method": "GET"},
            ]
        }
        self.assertEqual(
            self.helpers["find_stac_search_endpoint"]("https://data.example.org/v1/", root),
            "https://data.example.org/search",
        )

    def test_search_endpoint_rejects_post_only_or_missing_link(self):
        root = {"links": [{"rel": "search", "href": "/search", "method": "POST"}]}
        with self.assertRaisesRegex(ValueError, "POST-only"):
            self.helpers["find_stac_search_endpoint"]("https://data.example.org/", root)
        with self.assertRaises(ValueError):
            self.helpers["find_stac_search_endpoint"]("https://data.example.org/", {"links": []})
        malformed = {"links": [{"rel": "search", "href": "https://[invalid", "method": "GET"}]}
        with self.assertRaises(ValueError):
            self.helpers["find_stac_search_endpoint"]("https://data.example.org/", malformed)

    def test_search_url_encodes_core_filters_and_preserves_existing_query(self):
        result = self.helpers["build_stac_search_url"](
            "https://data.example.org/search?token=abc",
            bbox="106.6,-6.5,107.1,-6.0",
            datetime_range="2026-01-01/2026-03-31",
            collections="sentinel-2-l2a, landsat-c2-l2",
            limit=75,
        )
        parsed = urlsplit(result)
        self.assertEqual(parsed.scheme, "https")
        self.assertEqual(parsed.netloc, "data.example.org")
        params = dict(parse_qsl(parsed.query))
        self.assertEqual(params["token"], "abc")
        self.assertEqual(params["bbox"], "106.6,-6.5,107.1,-6.0")
        self.assertEqual(params["datetime"], "2026-01-01/2026-03-31")
        self.assertEqual(params["collections"], "sentinel-2-l2a,landsat-c2-l2")
        self.assertEqual(params["limit"], "75")

    def test_search_url_rejects_invalid_bbox_and_limit(self):
        build = self.helpers["build_stac_search_url"]
        for bbox in ("1,2,3", "1,2,3,4,5", "181,-1,182,1", "10,5,10,8", "10,8,20,5", "nan,0,1,1"):
            with self.subTest(bbox=bbox), self.assertRaises(ValueError):
                build("https://data.example.org/search", bbox=bbox)
        dateline = build("https://data.example.org/search", bbox="170,-10,-170,10")
        self.assertIn("bbox=170%2C-10%2C-170%2C10", dateline)
        for limit in (0, 1001, "not-a-number"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                build("https://data.example.org/search", limit=limit)


    def test_crawler_collects_failed_item_urls_for_partial_result_reporting(self):
        crawl = self.helpers["crawl_stac"]
        state = {"pages": 0, "capped": False, "post_next": False, "failed_items": []}

        def fail_item(url, failures=None):
            failures.append({"url": url, "error": "read timed out", "attempts": 2})
            return None

        self.helpers["fetch_json"] = fail_item
        crawl(
            "https://data.source.coop/planet/disasterdata/event/catalog.json",
            [], [], [],
            crawl_state=state,
            data={
                "id": "event",
                "links": [{"rel": "item", "href": "items/589-1048.json"}],
            },
        )

        self.assertEqual(len(state["failed_items"]), 1)
        self.assertTrue(state["failed_items"][0]["url"].endswith("/items/589-1048.json"))
        self.assertEqual(state["failed_items"][0]["attempts"], 2)

    def test_crawler_stops_after_item_cap_without_fetching_next_page(self):
        crawl = self.helpers["crawl_stac"]
        processed = []

        def process_item_data(item_url, feature, tiff_links, oam_items, inherited_context=None):
            processed.append(feature["id"])

        self.helpers["process_item_data"] = process_item_data
        all_links, tiff_links, oam_items = [], [], []
        state = {"pages": 0, "capped": False, "post_next": False}
        crawl(
            "https://data.example.org/search",
            all_links,
            tiff_links,
            oam_items,
            max_items=2,
            max_pages=5,
            crawl_state=state,
            data={
                "type": "FeatureCollection",
                "features": [
                    {"id": "one", "links": [{"rel": "self", "href": "/items/one"}]},
                    {"id": "two", "links": [{"rel": "self", "href": "/items/two"}]},
                    {"id": "three", "links": [{"rel": "self", "href": "/items/three"}]},
                ],
                "links": [{"rel": "next", "href": "/search?page=2", "method": "GET"}],
            },
        )
        self.assertEqual(processed, ["one", "two"])
        self.assertEqual(len(all_links), 2)
        self.assertTrue(state["capped"])

    def test_crawler_stops_at_page_cap_and_rejects_post_pagination(self):
        crawl = self.helpers["crawl_stac"]
        processed = []

        def process_item_data(item_url, feature, tiff_links, oam_items, inherited_context=None):
            processed.append(feature["id"])

        self.helpers["process_item_data"] = process_item_data
        all_links, tiff_links, oam_items = [], [], []
        page_state = {"pages": 0, "capped": False, "post_next": False}
        crawl(
            "https://data.example.org/search",
            all_links,
            tiff_links,
            oam_items,
            max_items=10,
            max_pages=1,
            crawl_state=page_state,
            data={
                "type": "FeatureCollection",
                "features": [{"id": "one"}],
                "links": [{"rel": "next", "href": "/search?page=2", "method": "GET"}],
            },
        )
        self.assertEqual(processed, ["one"])
        self.assertTrue(page_state["capped"])

        post_state = {"pages": 0, "capped": False, "post_next": False}
        crawl(
            "https://data.example.org/post-search",
            [],
            [],
            [],
            max_items=10,
            max_pages=5,
            crawl_state=post_state,
            data={
                "type": "FeatureCollection",
                "features": [{"id": "two"}],
                "links": [{"rel": "next", "href": "/post-search?page=2", "method": "POST"}],
            },
        )
        self.assertTrue(post_state["post_next"])


    def test_planet_root_lists_only_same_origin_event_catalogs(self):
        parse_events = self.helpers["parse_planet_disaster_events"]
        root_url = "https://data.source.coop/planet/disasterdata/catalog.json"
        root = {"links": [
            {"rel": "child", "title": "Bhutan GLOF", "href": "bhutan-glof/catalog.json"},
            {"rel": "child", "title": "External", "href": "https://evil.example/catalog.json"},
            {"rel": "item", "href": "not-an-event.json"},
            {"rel": "child", "href": "https://data.source.coop/planet/disasterdata/nepal-flood/catalog.json"},
            {"rel": "child", "href": "../other/catalog.json"},
        ]}
        events = parse_events(root_url, root)
        self.assertEqual([event["url"] for event in events], [
            "https://data.source.coop/planet/disasterdata/bhutan-glof/catalog.json",
            "https://data.source.coop/planet/disasterdata/nepal-flood/catalog.json",
        ])
        self.assertEqual(events[0]["title"], "Bhutan GLOF")

    def test_planet_directory_parser_accepts_only_direct_sourcecoop_event_folders(self):
        parse_directory = self.helpers["parse_planet_disaster_directory_events"]
        directory_url = "https://source.coop/planet/disasterdata/"
        html = """
            <a href="https://source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15">Tanzania</a>
            <a href="/planet/disasterdata/paraguay-floods-2026-12-11/">Paraguay</a>
            <a href="/planet/disasterdata/.portolan">Internal metadata</a>
            <a href="https://evil.example/planet/disasterdata/fake-event">External</a>
            <a href="/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json">Nested file</a>
        """
        events = parse_directory(directory_url, html)
        self.assertEqual([event["url"] for event in events], [
            "https://data.source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json",
            "https://data.source.coop/planet/disasterdata/paraguay-floods-2026-12-11/catalog.json",
        ])
        self.assertEqual(
            parse_directory("https://evil.example/planet/disasterdata/", html),
            [],
        )

    def test_planet_event_loader_supplements_root_and_validates_catalogs(self):
        helpers = self.helpers
        root_url = "https://data.source.coop/planet/disasterdata/catalog.json"
        tanzania_url = "https://data.source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json"
        invalid_url = "https://data.source.coop/planet/disasterdata/not-a-catalog/catalog.json"
        root_data = {
            "links": [{
                "rel": "child",
                "title": "Maldives Cyclone",
                "href": "maldives-cyclone/catalog.json",
            }]
        }
        html = """
            <a href="/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15">Tanzania</a>
            <a href="/planet/disasterdata/not-a-catalog">Not a catalog</a>
        """
        helpers["fetch_json"] = lambda url, **_kwargs: (
            root_data if url == root_url else
            {"type": "Catalog", "title": "Planet Crisis Response — Floods, Dar es Salaam, Tanzania (December 2026)",
             "description": "Tanzania event summary"} if url == tanzania_url else
            {"type": "FeatureCollection"}
        )

        class DirectoryResponse:
            text = html

            def raise_for_status(self):
                return None

        with patch.object(helpers["requests"], "get", return_value=DirectoryResponse()):
            events = helpers["load_planet_disaster_events"](root_url)

        self.assertEqual(len(events), 2)
        self.assertEqual(events[0]["url"], tanzania_url)
        self.assertIn("Dar es Salaam, Tanzania", events[0]["title"])
        self.assertEqual(events[0]["summary"], "Tanzania event summary")
        self.assertNotIn(invalid_url, [event["url"] for event in events])

    def test_planet_event_merge_adds_missing_events_without_duplicates(self):
        merge = self.helpers["merge_planet_disaster_events"]
        root_events = [{
            "title": "Maldives Cyclone",
            "summary": "",
            "url": "https://data.source.coop/planet/disasterdata/maldives-cyclone-kaani-2026-12-11/catalog.json",
        }]
        supplemental = [
            {
                "title": "Paraguay Floods",
                "summary": "",
                "url": "https://data.source.coop/planet/disasterdata/paraguay-floods-2026-12-11/catalog.json",
            },
            {
                "title": "Tanzania Floods",
                "summary": "",
                "url": "https://data.source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json",
            },
            root_events[0],
        ]
        merged = merge(root_events, supplemental)
        self.assertEqual([event["title"] for event in merged], [
            "Tanzania Floods",
            "Paraguay Floods",
            "Maldives Cyclone",
        ])

    def test_metadata_context_inherits_planet_license_provider_and_phase(self):
        merge = self.helpers["merge_stac_metadata_context"]
        root = merge({"license": "CC-BY-NC-4.0", "providers": [{"name": "Planet Labs PBC"}]})
        phase = merge({"id": "pre-event", "title": "Pre-event baseline imagery"}, root)
        item = merge({"id": "scene-1", "properties": {"datetime": "2026-10-27T00:00:00Z"}}, phase)
        self.assertEqual(item["license"], "CC-BY-NC-4.0")
        self.assertEqual(item["providers"][0]["name"], "Planet Labs PBC")
        self.assertEqual(item["phase"], "PRE")
        post = merge({"properties": {"phase": "post-event"}})
        self.assertEqual(post["phase"], "POST")

    def test_child_catalog_phase_overrides_ambiguous_parent_description(self):
        merge = self.helpers["merge_stac_metadata_context"]
        root = merge({
            "id": "tanzania-dar-es-salaam-floods-2026-12-15",
            "title": "Tanzania Dar es Salaam Floods",
            "description": "Catalog containing pre-event and post-event imagery.",
        })
        self.assertNotIn("phase", root)

        pre = merge({
            "id": "pre-event",
            "title": "Pre-event imagery",
        }, root)
        post = merge({
            "id": "post-event",
            "title": "Post-event imagery",
        }, root)
        self.assertEqual(pre["phase"], "PRE")
        self.assertEqual(post["phase"], "POST")

        post_item = merge({
            "id": "20261216_085605_80_3013",
            "properties": {"datetime": "2026-12-16T08:56:05Z"},
        }, post)
        self.assertEqual(post_item["phase"], "POST")

    def test_crawler_passes_parent_metadata_context_to_scene_items(self):
        crawl = self.helpers["crawl_stac"]
        fetched = {
            "https://data.source.coop/planet/disasterdata/event/pre-event/catalog.json": {
                "id": "pre-event", "title": "Pre-event baseline",
                "links": [{"rel": "item", "href": "items/scene.json"}],
            },
            "https://data.source.coop/planet/disasterdata/event/pre-event/items/scene.json": {
                "id": "scene-1", "properties": {"datetime": "2026-10-27T00:00:00Z"}, "assets": {},
            },
        }
        self.helpers["fetch_json"] = lambda url, **_kwargs: fetched.get(url)
        captured = []
        def capture_item(item_url, feature, tiff_links, oam_items, inherited_context=None):
            captured.append(inherited_context or {})
        self.helpers["process_item_data"] = capture_item
        crawl(
            "https://data.source.coop/planet/disasterdata/event/catalog.json",
            [], [], [],
            data={
                "id": "event", "license": "CC-BY-NC-4.0",
                "providers": [{"name": "Planet Labs PBC"}],
                "links": [{"rel": "child", "href": "pre-event/catalog.json"}],
            },
        )
        self.assertEqual(len(captured), 1)
        self.assertEqual(captured[0]["phase"], "PRE")
        self.assertEqual(captured[0]["license"], "CC-BY-NC-4.0")

    def test_planet_asset_selection_uses_visual_cog_not_analytic_or_masks(self):
        select_asset = self.helpers["generate_tiff_url_from_stac"]
        item_url = "https://data.source.coop/planet/disasterdata/event/items/scene.json"
        item = {"assets": {
            "analytic": {"href": "analytic.tif", "roles": ["data"], "type": "image/tiff; application=geotiff"},
            "udm2": {"href": "udm2.tif", "roles": ["data", "mask"], "type": "image/tiff"},
            "visual": {"href": "visual.tif", "roles": ["data", "visual"], "type": "image/tiff"},
        }}
        self.assertEqual(select_asset(item_url, item)[0],
            "https://data.source.coop/planet/disasterdata/event/items/visual.tif")
        self.assertIsNone(select_asset(item_url, {"assets": {
            "analytic": {"href": "analytic.tif", "roles": ["data"], "type": "image/tiff"},
            "udm": {"href": "udm.tif", "roles": ["data", "mask"], "type": "image/tiff"},
        }})[0])


    def test_planet_oam_metadata_has_source_specific_provider_and_license_fallbacks(self):
        extract = self.helpers["extract_oam_metadata"]
        item_url = "https://data.source.coop/planet/disasterdata/bhutan-glof/items/scene.json"
        metadata = extract(item_url, {"id": "scene-1", "properties": {}, "assets": {}}, "")
        self.assertEqual(metadata["provider"], "Planet Labs PBC")
        self.assertEqual(metadata["stac_license_reference"], "CC-BY-NC-4.0")

    def test_sourcecoop_planet_browser_urls_normalize_to_stac_catalogs(self):
        normalize = self.helpers["normalize_planet_disaster_browser_url"]
        self.assertEqual(
            normalize("https://source.coop/planet/disasterdata/bhutan-shintaphu-glof-2026-10-29"),
            "https://data.source.coop/planet/disasterdata/bhutan-shintaphu-glof-2026-10-29/catalog.json",
        )
        self.assertEqual(
            normalize("https://source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json"),
            "https://data.source.coop/planet/disasterdata/tanzania-dar-es-salaam-floods-2026-12-15/catalog.json",
        )
        self.assertEqual(
            normalize("https://source.coop/planet/disasterdata/"),
            "https://data.source.coop/planet/disasterdata/catalog.json",
        )
        unchanged = "https://data.source.coop/planet/disasterdata/catalog.json"
        self.assertEqual(normalize(unchanged), unchanged)
        self.assertEqual(
            normalize("https://source.coop/other-dataset/example"),
            "https://source.coop/other-dataset/example",
        )

    def test_vantor_root_lists_only_same_origin_event_catalogs(self):
        is_root = self.helpers["is_vantor_open_data_root_url"]
        is_catalog = self.helpers["is_vantor_open_data_catalog_url"]
        parse_events = self.helpers["parse_vantor_open_data_events"]
        root_url = "https://vantor-opendata.s3.amazonaws.com/events/catalog.json"
        root = {"links": [
            {"rel": "child", "title": "Venezuela Earthquake", "href": "Venezuela-Earthquake-Jun-2026/catalog.json"},
            {"rel": "collection", "title": "Wildfire", "href": "California-Wildfire-Aug-2026/collection.json"},
            {"rel": "child", "title": "External", "href": "https://evil.example/events/catalog.json"},
            {"rel": "item", "href": "not-an-event.json"},
            {"rel": "child", "href": "https://vantor-opendata.s3.amazonaws.com/other/catalog.json"},
            {"rel": "child", "href": "http://vantor-opendata.s3.amazonaws.com/events/insecure/catalog.json"},
        ]}
        self.assertTrue(is_root(root_url))
        self.assertFalse(is_root("https://vantor-opendata.s3.amazonaws.com/events/"))
        self.assertTrue(is_catalog("https://vantor-opendata.s3.amazonaws.com/events/Venezuela-Earthquake-Jun-2026/catalog.json"))
        events = parse_events(root_url, root)
        self.assertEqual([event["url"] for event in events], [
            "https://vantor-opendata.s3.amazonaws.com/events/Venezuela-Earthquake-Jun-2026/catalog.json",
            "https://vantor-opendata.s3.amazonaws.com/events/California-Wildfire-Aug-2026/collection.json",
        ])
        self.assertEqual(events[0]["title"], "Venezuela Earthquake")

    def test_vantor_metadata_falls_back_to_program_provider_and_license(self):
        item_url = "https://vantor-opendata.s3.amazonaws.com/events/example/items/scene.json"
        item = {"id": "scene-1", "properties": {}, "assets": {}}
        metadata = self.helpers["extract_oam_metadata"](item_url, item, "")
        self.assertEqual(metadata["provider"], "Vantor")
        self.assertEqual(metadata["stac_license_reference"], "CC-BY-NC-4.0")

    def test_oam_remote_prefill_contains_source_url_and_stac_external_url(self):
        build = self.helpers["build_oam_prefill_url"]
        url = build(
            title="Vantor event scene",
            source_url="https://vantor-opendata.s3.amazonaws.com/events/example/scene.tif",
            provider="Vantor",
            license="CC-BY-NC-4.0",
            external_url="https://vantor-opendata.s3.amazonaws.com/events/example/items/scene.json",
        )
        params = dict(parse_qsl(urlsplit(url).fragment))
        self.assertEqual(urlsplit(url).scheme, "https")
        self.assertEqual(urlsplit(url).netloc, "upload.imagery.hotosm.org")
        self.assertEqual(params["source_url"], "https://vantor-opendata.s3.amazonaws.com/events/example/scene.tif")
        self.assertEqual(params["external_url"], "https://vantor-opendata.s3.amazonaws.com/events/example/items/scene.json")
        self.assertNotIn("github.com", params["source_url"])

    def test_planet_root_is_not_an_event_catalog(self):
        is_root = self.helpers["is_planet_disaster_root_url"]
        self.assertTrue(is_root("https://data.source.coop/planet/disasterdata/catalog.json"))
        self.assertFalse(is_root("https://data.source.coop/planet/disasterdata/bhutan-glof/catalog.json"))
        self.assertFalse(is_root("http://data.source.coop/planet/disasterdata/catalog.json"))

    def test_thumbnail_requires_explicit_thumbnail_role_and_https_image(self):
        helper = self.helpers["find_stac_thumbnail_url"]
        item_url = "https://data.example.org/items/scene.json"
        item = {
            "assets": {
                "visual": {"href": "https://data.example.org/scene.tif", "roles": ["data"], "type": "image/tiff"},
                "preview": {"href": "../preview.jpg", "roles": ["thumbnail"], "type": "image/jpeg"},
            }
        }
        self.assertEqual(helper(item, item_url), "https://data.example.org/preview.jpg")
        self.assertIsNone(helper({"assets": {"preview": {"href": "http://bad.example.org/a.jpg", "roles": ["thumbnail"]}}}, item_url))
        self.assertIsNone(helper({"assets": {"visual": {"href": "https://data.example.org/a.jpg", "roles": ["data"]}}}, item_url))
        malformed = {"assets": {"thumbnail": {"href": "https://[invalid", "roles": ["thumbnail"], "type": "image/jpeg"}}}
        self.assertIsNone(helper(malformed, item_url))


    def test_provider_agnostic_tile_template_builds_editor_urls(self):
        build = self.helpers["build_editor_tile_urls"]
        tasking_manager, josm = build("https://tiles.example.org/{z}/{x}/{y}.png")
        self.assertEqual(tasking_manager, "https://tiles.example.org/{z}/{x}/{y}.png")
        self.assertEqual(josm, "tms:https://tiles.example.org/{zoom}/{x}/{y}.png")

    def test_provider_agnostic_tile_template_normalizes_zoom_placeholder(self):
        build = self.helpers["build_editor_tile_urls"]
        tasking_manager, josm = build("https://tiles.example.org/{zoom}/{x}/{y}.png?style=visual")
        self.assertEqual(tasking_manager, "https://tiles.example.org/{z}/{x}/{y}.png?style=visual")
        self.assertEqual(josm, "tms:https://tiles.example.org/{zoom}/{x}/{y}.png?style=visual")

    def test_provider_agnostic_tile_template_rejects_invalid_or_unsafe_urls(self):
        build = self.helpers["build_editor_tile_urls"]
        invalid_templates = [
            "http://tiles.example.org/{z}/{x}/{y}.png",
            "https://tiles.example.org/{z}/{x}.png",
            "https://tiles.example.org/{z}/{x}/{y}/{zoom}.png",
            "https://user:password@tiles.example.org/{z}/{x}/{y}.png",
            "https://tiles.example.org/{z}/{x}/{y}/{time}.png",
            "https://[invalid/{z}/{x}/{y}.png",
        ]
        for template in invalid_templates:
            with self.subTest(template=template), self.assertRaises(ValueError):
                build(template)


if __name__ == "__main__":
    unittest.main()
