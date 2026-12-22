import ast
import re
import unittest
from html import escape
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
WANTED = {
    "MONTHS", "_MONTH_PATTERN", "disaster_event_date", "disaster_event_label",
    "build_disaster_event_list", "describe_image_count", "duplicate_badge", "preview_image_html",
}


def load_helpers():
    tree = ast.parse((ROOT / "app.py").read_text(encoding="utf-8"))
    nodes = [
        node for node in tree.body
        if getattr(node, "name", None) in WANTED
        or isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) in WANTED
    ]
    namespace = {"re": re, "escape": escape, "urlsplit": urlsplit}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "app.py", "exec"), namespace)
    return namespace


PLANET = "https://data.source.coop/planet/disasterdata/"
VANTOR = "https://vantor-opendata.s3.amazonaws.com/events/"


class EventListTests(unittest.TestCase):
    def setUp(self):
        self.app = load_helpers()

    def test_real_event_names_become_consistent_labels(self):
        label = self.app["disaster_event_label"]
        cases = [
            ("Planet Crisis Response — Floods, Dar es Salaam, Tanzania (December 2026)",
             PLANET + "tanzania-dar-es-salaam-floods-2026-12-15/catalog.json", "Planet",
             "Floods, Dar es Salaam, Tanzania (Dec 2026) · Planet"),
            ("Planet Crisis Response — Gironde/Landes Wildfire, France (2026)",
             PLANET + "gironde-wildfire-2026/catalog.json", "Planet",
             "Gironde/Landes Wildfire, France (2026) · Planet"),
            ("Bordeaux France Wildfire July 2026",
             VANTOR + "Bordeaux-France-Wildfire-July-2026/collection.json", "Vantor",
             "Bordeaux France Wildfire (Jul 2026) · Vantor"),
            ("Test event", "https://example.org/test/catalog.json", "Planet", "Test event · Planet"),
        ]
        for title, url, provider, expected in cases:
            with self.subTest(title=title):
                self.assertEqual(label(title, url, provider), expected)

    def test_providers_are_merged_newest_first(self):
        events = self.app["build_disaster_event_list"]({
            "Planet": [
                {"title": "A", "url": PLANET + "a-2026-08-26/catalog.json"},
                {"title": "B", "url": PLANET + "b-2026-12-15/catalog.json"},
            ],
            "Vantor": [{"title": "C", "url": VANTOR + "C-Oct-2026/collection.json"}],
        })
        self.assertEqual([event["label"][0] for event in events], ["B", "C", "A"])

    def test_image_count_line(self):
        describe = self.app["describe_image_count"]
        self.assertEqual(describe(6, 1, 5), "6 images: 1 before, 5 after")
        self.assertEqual(describe(1, 0, 0), "1 image")
        self.assertEqual(describe(4, 0, 3), "4 images: 3 after, 1 not labelled")

    def test_badge_never_calls_a_failed_or_partial_check_clear(self):
        badge = self.app["duplicate_badge"]
        self.assertEqual(badge(None)[0], "Not checked")
        self.assertEqual(badge({"exists": True, "status_str": "Already exists"})[0], "Already on OpenAerialMap")
        self.assertEqual(
            badge({"exists": True, "status_str": "Already exists (capture date unknown)"})[0],
            "Possible duplicate",
        )
        self.assertEqual(badge({"exists": False, "error": "timeout", "status_str": "Check Failed"})[0], "Could not check")
        self.assertEqual(
            badge({"exists": False, "status_str": "Inconclusive: limit", "note": "Same area"})[0],
            "Check incomplete",
        )
        self.assertEqual(
            badge({"exists": False, "status_str": "Not found", "note": "Same area"})[0],
            "Same place, different date",
        )
        self.assertEqual(badge({"exists": False, "status_str": "Not found"}), ("Not found on OpenAerialMap", "green"))

    def test_preview_escapes_provider_text(self):
        html = self.app["preview_image_html"]('https://x.test/a.jpg?a=1&b="', '"><script>')
        self.assertNotIn("<script>", html)
        self.assertIn("a=1&amp;b=&quot;", html)


if __name__ == "__main__":
    unittest.main()
