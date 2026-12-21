"""Regression tests for generic STAC XYZ/TMS handoff URL formatting."""
import ast
from pathlib import Path
import re
import unittest
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]


def load_builder():
    source = (ROOT / "app.py").read_text(encoding="utf-8")
    tree = ast.parse(source, filename="app.py")
    function = next(
        node for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "build_editor_tile_urls"
    )
    namespace = {"re": re, "urlsplit": urlsplit}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "app.py", "exec"), namespace)
    return namespace["build_editor_tile_urls"]


class EditorTileURLTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.build_urls = staticmethod(load_builder())

    def test_xyz_z_template_formats_for_tasking_manager_and_josm(self):
        source = "https://tiles.example.org/{z}/{x}/{y}.png?token=abc"
        tasking, josm = self.build_urls(source)
        self.assertEqual(tasking, source)
        self.assertEqual(josm, "tms:https://tiles.example.org/{zoom}/{x}/{y}.png?token=abc")

    def test_xyz_zoom_template_formats_for_tasking_manager_and_josm(self):
        source = "https://tiles.example.org/{zoom}/{x}/{y}.png"
        tasking, josm = self.build_urls(source)
        self.assertEqual(tasking, "https://tiles.example.org/{z}/{x}/{y}.png")
        self.assertEqual(josm, "tms:" + source)

    def test_rejects_non_https_and_credential_bearing_urls(self):
        invalid = [
            "http://tiles.example.org/{z}/{x}/{y}.png",
            "https://user:password@tiles.example.org/{z}/{x}/{y}.png",
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build_urls(value)

    def test_rejects_missing_or_duplicate_coordinate_placeholders(self):
        invalid = [
            "https://tiles.example.org/{z}/{x}.png",
            "https://tiles.example.org/{z}/{x}/{y}/{y}.png",
            "https://tiles.example.org/{z}/{x}/{x}/{y}.png",
            "https://tiles.example.org/{z}/{x}/{y}/{zoom}.png",
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build_urls(value)

    def test_rejects_stac_cog_and_unsupported_placeholders(self):
        invalid = [
            "https://data.example.org/collection/items/scene.json",
            "https://data.example.org/scene.tif",
            "https://tiles.example.org/{z}/{x}/{y}/{s}.png",
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build_urls(value)

    def test_rejects_malformed_url_and_spaces(self):
        invalid = [
            "https://[invalid]/{z}/{x}/{y}.png",
            "https://tiles.example.org/path with spaces/{z}/{x}/{y}.png",
        ]
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.build_urls(value)


if __name__ == "__main__":
    unittest.main()
