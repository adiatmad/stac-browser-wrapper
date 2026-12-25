import ast
import re
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit


ROOT = Path(__file__).resolve().parents[1]
APP_SOURCE = (ROOT / "app.py").read_text(encoding="utf-8")
APP_TREE = ast.parse(APP_SOURCE, filename="app.py")


class FakeResponse:
    def __init__(self, payload, status_code=200):
        self.payload = payload
        self.status_code = status_code

    def json(self):
        return self.payload


class FakeRequests:
    def __init__(self, responses, lookup_response=None):
        self.responses = list(responses)
        self.lookup_response = lookup_response or FakeResponse({}, status_code=404)
        self.calls = []
        self.lookup_calls = []

    def get(self, url, **kwargs):
        if url == "https://upload.imagery.hotosm.org/api/v1/uploads/lookup":
            self.lookup_calls.append((url, kwargs))
            response = self.lookup_response
        else:
            self.calls.append((url, kwargs))
            if not self.responses:
                raise AssertionError("Unexpected extra OAM request")
            response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def load_duplicate_checker(fake_requests, overlap=0.0, iou=None):
    wanted = {
        "generate_oam_map_link",
        "_fetch_oam_duplicate_features",
        "parse_utc_day",
        "compare_capture_day",
        "check_oam_duplicate",
    }
    nodes = [
        node for node in APP_TREE.body
        if isinstance(node, ast.FunctionDef) and node.name in wanted
    ]
    namespace = {
        "Any": Any,
        "date": date,
        "datetime": datetime,
        "timezone": timezone,
        "re": re,
        "requests": fake_requests,
        "HOTOSM_STAC_SEARCH_API": "https://api.imagery.hotosm.org/stac/search",
        "OAM_COLLECTIONS": ("openaerialmap", "planet-opendata"),
        "OAM_UPLOAD_LOOKUP_API": (
            "https://upload.imagery.hotosm.org/api/v1/uploads/lookup"
        ),
        "urljoin": urljoin,
        "urlsplit": urlsplit,
        "parse_bbox_2d": lambda bbox: bbox[:4] if bbox and len(bbox) >= 4 else None,
        "calculate_exact_iou": iou or (lambda _geometry, bbox: overlap if bbox == [9, 9, 9, 9] else 0.0),
    }
    exec(
        compile(ast.Module(body=nodes, type_ignores=[]), "app.py", "exec"),
        namespace,
    )
    return namespace["check_oam_duplicate"]


def page(features=None, next_href=None, method=None):
    links = []
    if next_href:
        link = {"rel": "next", "href": next_href}
        if method:
            link["method"] = method
        links.append(link)
    return FakeResponse({"type": "FeatureCollection", "features": features or [], "links": links})


class OAMDuplicateCheckTests(unittest.TestCase):
    def meta(self, provider_item_id="scene-12"):
        return {
            "provider_item_id": provider_item_id,
            "bbox": [100.0, -5.0, 101.0, -4.0],
            "geometry": None,
        }

    def test_successful_external_id_lookup_returns_oam_item_id(self):
        requests = FakeRequests(
            [],
            lookup_response=FakeResponse({
                "external_id": "scene-12",
                "upload_id": "30360d39-850c-46df-8ef0-fe3fcf47ccca",
                "item_id": "30360d39-850c-46df-8ef0-fe3fcf47ccca",
                "status": "Succeeded",
            }),
        )
        result = load_duplicate_checker(requests)(self.meta())

        self.assertTrue(result["exists"])
        self.assertEqual(result["oam_id"], "30360d39-850c-46df-8ef0-fe3fcf47ccca")
        self.assertEqual(result["status_str"], "Already exists (External ID match)")
        self.assertIn("/30360d39-850c-46df-8ef0-fe3fcf47ccca", result["link"])
        self.assertEqual(requests.lookup_calls[0][1]["params"], {"external_id": "scene-12"})
        self.assertEqual(len(requests.lookup_calls), 1)

    def test_malformed_successful_lookup_is_a_check_failure(self):
        requests = FakeRequests(
            [],
            lookup_response=FakeResponse({
                "external_id": "different-source",
                "item_id": "oam-upload-uuid",
                "status": "Succeeded",
            }),
        )
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertIn("invalid published-upload response", result["status_str"])
        self.assertEqual(len(requests.calls), 0)

    def test_stac_oam_external_id_matches_source_id(self):
        requests = FakeRequests([
            page([{
                "id": "oam-upload-uuid",
                "properties": {"oam:external_id": "scene-12"},
            }])
        ])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertTrue(result["exists"])
        self.assertEqual(result["oam_id"], "oam-upload-uuid")
        self.assertEqual(result["status_str"], "Already exists (External ID match)")

    def test_lookup_failure_does_not_claim_item_is_missing(self):
        requests = FakeRequests(
            [],
            lookup_response=ConnectionError("OAM lookup unavailable"),
        )
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertTrue(result["status_str"].startswith("Check Failed"))
        self.assertEqual(len(requests.lookup_calls), 1)

    def test_exact_item_id_matches(self):
        requests = FakeRequests([page([{"id": "scene-12", "properties": {"title": "Other title"}}])])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertTrue(result["exists"])
        self.assertEqual(result["oam_id"], "scene-12")
        self.assertEqual(result["status_str"], "Already exists (Exact ID match)")
        self.assertEqual(result["pages_checked"], 1)
        self.assertFalse(requests.calls[0][1]["allow_redirects"])

    def test_image_that_openaerialmap_takes_from_the_provider_is_found(self):
        requests = FakeRequests([page([
            {"id": "no-date", "bbox": [9, 9, 9, 9]},
            {"id": "scene-12", "collection": "planet-opendata"},
        ])])
        result = load_duplicate_checker(requests, overlap=0.8)(self.meta())

        self.assertEqual(result["status_str"], "Already exists (Exact ID match)")
        self.assertTrue(result["link"].endswith("/collections/planet-opendata/items/scene-12"))

    def test_link_to_the_original_item_is_an_identifier_match(self):
        # Planet's merged mosaics get another ID on OpenAerialMap.
        source = "https://data.example.org/items/mosaic.json"
        item = {"id": "event-mosaic", "collection": "planet-opendata", "links": [{"rel": "derived_from", "href": source}]}
        for url, exists in ((source, True), ("https://data.example.org/other.json", False), (None, False)):
            requests = FakeRequests([page([item])])
            result = load_duplicate_checker(requests)({**self.meta("mosaic"), "item_url": url})
            self.assertEqual(result["exists"], exists)

    def test_title_substring_is_not_an_identifier_match(self):
        requests = FakeRequests([
            page([{"id": "unrelated-item", "properties": {"title": "Old scene-12 imagery"}}])
        ])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertIn("Not found", result["status_str"])

    def test_follows_next_page_and_finds_exact_id_beyond_first_page(self):
        requests = FakeRequests([
            page([{"id": "other-item"}], "?cursor=second"),
            page([{"id": "scene-12"}]),
        ])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertTrue(result["exists"])
        self.assertEqual(result["pages_checked"], 2)
        self.assertEqual(len(requests.calls), 2)
        self.assertEqual(requests.calls[0][1]["params"], {
            "collections": "openaerialmap,planet-opendata", "bbox": "100.0,-5.0,101.0,-4.0", "limit": 100,
        })
        self.assertIsNone(requests.calls[1][1]["params"])

    def test_spatial_duplicate_is_checked_on_later_pages(self):
        requests = FakeRequests([
            page([{"id": "first-item"}], "?cursor=second"),
            page([{"id": "spatial-match", "bbox": [9, 9, 9, 9]}]),
        ])
        result = load_duplicate_checker(requests, overlap=0.8)(self.meta())

        self.assertTrue(result["exists"])
        self.assertEqual(result["oam_id"], "spatial-match")
        self.assertIn("Spatial Overlap 80%", result["status_str"])

    def overlap_result(self, scene_datetime, *properties):
        items = [
            {"id": f"oam-{index}", "bbox": [9, 9, 9, 9], "properties": value}
            for index, value in enumerate(properties)
        ]
        meta = {**self.meta(), "raw_datetime": scene_datetime}
        return load_duplicate_checker(FakeRequests([page(items)]), overlap=0.8)(meta)

    def test_same_area_on_another_date_is_a_note_not_a_duplicate(self):
        result = self.overlap_result(
            "2026-08-30T04:37:51Z", {"datetime": "2023-01-01T00:00:00Z"}
        )

        self.assertFalse(result["exists"])
        self.assertTrue(result["status_str"].startswith("Not found"))
        self.assertEqual(result["note"], "Same area, different date (2023-01-01)")
        self.assertEqual(result["link"], "")
        self.assertIn("/oam-0", result["related_link"])

    def test_same_area_on_the_same_day_is_a_duplicate(self):
        result = self.overlap_result(
            "2026-08-30T04:37:51.1234567Z", {"datetime": "2026-08-30T00:00:00Z"}
        )

        self.assertTrue(result["exists"])
        self.assertIn("same date", result["status_str"])

    def test_capture_day_is_compared_in_utc(self):
        result = self.overlap_result(
            "2026-08-31T02:00:00+07:00", {"datetime": "2026-08-30T19:00:00Z"}
        )
        self.assertTrue(result["exists"])

    def test_different_date_does_not_hide_a_later_real_duplicate(self):
        result = self.overlap_result(
            "2026-08-30T04:37:51Z",
            {"datetime": "2023-01-01T00:00:00Z"},
            {"datetime": "2026-08-30T00:00:00Z"},
        )
        self.assertTrue(result["exists"])
        self.assertEqual(result["oam_id"], "oam-1")

    def test_date_range_is_used_when_datetime_is_null(self):
        dates = {
            "datetime": None,
            "start_datetime": "2026-08-01T00:00:00Z",
            "end_datetime": "2026-08-31T00:00:00Z",
        }
        self.assertTrue(self.overlap_result("2026-08-30T04:37:51Z", dates)["exists"])
        outside = self.overlap_result("2026-09-30T04:37:51Z", dates)
        self.assertFalse(outside["exists"])
        self.assertIn("2026-08-01 to 2026-08-31", outside["note"])

    def test_unknown_date_still_warns(self):
        result = self.overlap_result("", {"datetime": "2023-01-01T00:00:00Z"})
        self.assertTrue(result["exists"])
        self.assertIn("check manually", result["status_str"])

    def test_missing_footprint_uses_the_scene_bounding_box(self):
        seen = []
        requests = FakeRequests([page([{"id": "corner", "bbox": [100.9, -4.1, 102, -3]}])])
        checker = load_duplicate_checker(
            requests, iou=lambda geometry, _bbox: seen.append(geometry) or 0.0
        )
        self.assertFalse(checker(self.meta())["exists"])
        ring = seen[0]["coordinates"][0]
        self.assertEqual([ring[0], ring[2]], [[100.0, -5.0], [101.0, -4.0]])

    def test_page_cap_is_inconclusive_not_ready_for_submission(self):
        responses = [
            page([{"id": f"item-{index}"}], f"?cursor={index + 1}")
            for index in range(10)
        ]
        requests = FakeRequests(responses)
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertTrue(result["status_str"].startswith("Inconclusive"))
        self.assertEqual(result["pages_checked"], 10)
        self.assertEqual(len(requests.calls), 10)

    def test_item_cap_applies_if_server_ignores_requested_page_size(self):
        requests = FakeRequests([page([{"id": f"item-{index}"} for index in range(1001)])])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertTrue(result["status_str"].startswith("Inconclusive"))
        self.assertEqual(result["pages_checked"], 1)
        self.assertEqual(len(requests.calls), 1)

    def test_rejects_next_link_to_another_host(self):
        requests = FakeRequests([page([], "https://attacker.example/collect")])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertIn("Check Failed", result["status_str"])
        self.assertEqual(len(requests.calls), 1)

    def test_rejects_non_get_pagination(self):
        requests = FakeRequests([page([], "?cursor=second", method="POST")])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertIn("unsupported non-GET", result["status_str"])
        self.assertEqual(len(requests.calls), 1)

    def test_rejects_repeated_next_link(self):
        requests = FakeRequests([
            page([], "?cursor=repeat"),
            page([], "?cursor=repeat"),
        ])
        result = load_duplicate_checker(requests)(self.meta())

        self.assertFalse(result["exists"])
        self.assertIn("repeated next link", result["status_str"])
        self.assertEqual(len(requests.calls), 2)

    def test_missing_bbox_is_not_reported_as_not_found(self):
        requests = FakeRequests([])
        result = load_duplicate_checker(requests)({"provider_item_id": "scene-12"})

        self.assertFalse(result["exists"])
        self.assertTrue(result["status_str"].startswith("Unable to check"))
        self.assertEqual(len(requests.calls), 0)


if __name__ == "__main__":
    unittest.main()
