from __future__ import annotations

import ast
import json
import math
import ntpath
import re
import unittest
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app.py"
FUNCTIONS = {
    "parse_oam_gdalinfo_report",
    "suggest_oam_product_type",
    "_normalise_windows_path",
    "gdal_report_matches_path",
    "has_usable_geotransform",
    "build_osgeo4w_commands",
    "build_oam_cog_command",
    "build_osgeo4w_verify_commands",
    "_local_decoded_bytes",
    "validate_local_oam_raster",
}
CONSTANTS = {"OAM_SUPPORTED_PRODUCTS", "OAM_MAX_UPLOAD_BYTES"}


def load_helpers():
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"), filename="app.py")
    body = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in FUNCTIONS:
            body.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id in CONSTANTS
            for target in node.targets
        ):
            body.append(node)
    namespace = {
        "Any": Any,
        "json": json,
        "math": math,
        "ntpath": ntpath,
        "re": re,
    }
    exec(compile(ast.Module(body=body, type_ignores=[]), str(SOURCE), "exec"), namespace)
    return namespace


class OSGeo4WReportWorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.helpers = load_helpers()

    def sample_info(self, *, driver="GTiff", dtype="Byte", count=3, colors=None):
        colors = colors or ["Red", "Green", "Blue"][:count]
        return {
            "description": r"D:\imagery folder\orthomosaic.tif",
            "files": [r"D:\imagery folder\orthomosaic.tif"],
            "driverShortName": driver,
            "size": [1000, 500],
            "geoTransform": [106.9, 0.00001, 0, -6.2, 0, -0.00001],
            "coordinateSystem": {
                "wkt": "WGS 84",
                "id": {"authority": "EPSG", "code": 4326},
            },
            "wgs84Extent": {
                "type": "Polygon",
                "coordinates": [[[106.9, -6.2], [106.91, -6.2], [106.91, -6.21], [106.9, -6.2]]],
            },
            "metadata": {"IMAGE_STRUCTURE": {"COMPRESSION": "DEFLATE"}},
            "bands": [
                {
                    "band": index + 1,
                    "type": dtype,
                    "colorInterpretation": colors[index] if index < len(colors) else "Undefined",
                    "block": [512, 512],
                    "overviews": [],
                    "noDataValue": 0,
                }
                for index in range(count)
            ],
        }

    def test_complete_json_report_and_incomplete_report(self):
        info = self.sample_info()
        parsed = self.helpers["parse_oam_gdalinfo_report"](json.dumps(info))
        self.assertEqual(parsed["size"], [1000, 500])
        with self.assertRaisesRegex(ValueError, "GDAL JSON report is incomplete"):
            self.helpers["parse_oam_gdalinfo_report"]('{"driverShortName":"GTiff"}')

    def test_report_path_must_match_or_be_explicitly_unverified(self):
        info = self.sample_info()
        matches = self.helpers["gdal_report_matches_path"]
        self.assertIs(matches(info, r"D:\imagery folder\orthomosaic.tif"), True)
        self.assertIs(matches(info, r"D:\other\orthomosaic.tif"), False)
        info.pop("description")
        info.pop("files")
        self.assertIsNone(matches(info, r"D:\imagery folder\orthomosaic.tif"))

    def test_osgeo4w_commands_save_copy_and_offer_notepad_fallback(self):
        commands = self.helpers["build_osgeo4w_commands"](r"D:\imagery folder\orthomosaic.tif")
        self.assertEqual(commands["version"], "gdalinfo --version")
        self.assertEqual(commands["cog_driver"], "gdalinfo --format COG")
        self.assertEqual(
            commands["report"],
            r'gdalinfo -json "D:\imagery folder\orthomosaic.tif" > "%USERPROFILE%\gdal-report.json"',
        )
        self.assertEqual(commands["copy_report"], r'clip < "%USERPROFILE%\gdal-report.json"')
        self.assertEqual(commands["notepad"], r'notepad "%USERPROFILE%\gdal-report.json"')
        self.assertIn("Get-Item -LiteralPath 'D:\\imagery folder\\orthomosaic.tif'", commands["size"])
        one_line = commands["all"]
        self.assertNotIn("\n", one_line)
        self.assertLess(one_line.index("gdalinfo --version"), one_line.index("gdalinfo --format COG"))
        self.assertLess(one_line.index("gdalinfo --format COG"), one_line.index("gdalinfo -json"))
        self.assertLess(one_line.index("gdalinfo -json"), one_line.index("clip <"))
        self.assertLess(one_line.index("clip <"), one_line.index("Get-Item -LiteralPath"))
        with self.assertRaisesRegex(ValueError, "full absolute Windows path"):
            self.helpers["build_osgeo4w_commands"]("orthomosaic.tif")

    def test_affine_transform_rejects_missing_singular_and_non_finite_values(self):
        check = self.helpers["has_usable_geotransform"]
        info = self.sample_info()
        self.assertTrue(check(info))
        info["geoTransform"] = [0, 0, 0, 0, 0, 0]
        self.assertFalse(check(info))
        info["geoTransform"] = [0, float("nan"), 0, 0, 0, 1]
        self.assertFalse(check(info))
        info["geoTransform"] = [0, float("inf"), 0, 0, 0, 1]
        self.assertFalse(check(info))
        info.pop("geoTransform")
        self.assertFalse(check(info))

    def test_product_detection_does_not_guess_ambiguous_fourth_band_as_alpha(self):
        suggest = self.helpers["suggest_oam_product_type"]
        self.assertEqual(suggest(self.sample_info()), "visual")
        self.assertEqual(
            suggest(self.sample_info(dtype="Float32", count=1, colors=["Gray"])),
            "elevation",
        )
        self.assertEqual(
            suggest(self.sample_info(count=4, colors=["Red", "Green", "Blue", "Undefined"])),
            "multispectral",
        )

    def test_product_aware_validation_checks_visual_bands_and_native_products(self):
        validate = self.helpers["validate_local_oam_raster"]
        visual = validate(self.sample_info(), "visual", 1024)
        self.assertNotEqual(visual["status"], "FAIL")
        invalid_visual = validate(
            self.sample_info(dtype="Float32", count=4, colors=["Red", "Green", "Blue", "Undefined"]),
            "visual",
            1024,
        )
        self.assertEqual(invalid_visual["status"], "FAIL")
        native = validate(
            self.sample_info(dtype="Float32", count=1, colors=["Gray"]),
            "elevation",
            1024,
        )
        native_check = next(item for item in native["checks"] if item["name"] == "Native data preservation")
        self.assertEqual(native_check["status"], "PASS")

    def test_upload_size_is_required_and_default_limit_is_enforced(self):
        validate = self.helpers["validate_local_oam_raster"]
        info = self.sample_info()
        no_size = validate(info, "visual")
        size_check = next(item for item in no_size["checks"] if item["name"] == "Source file size")
        self.assertEqual(size_check["status"], "WARN")
        too_large = validate(info, "visual", 101 * 1024**3)
        size_check = next(item for item in too_large["checks"] if item["name"] == "Source file size")
        self.assertEqual(size_check["status"], "FAIL")
        within_limit = validate(info, "visual", 100 * 1024**3)
        size_check = next(item for item in within_limit["checks"] if item["name"] == "Source file size")
        self.assertEqual(size_check["status"], "PASS")

    def test_cog_command_is_guarded_and_never_resamples_or_overwrites(self):
        build = self.helpers["build_oam_cog_command"]
        command = build(r"D:\scene.ecw", r"D:\scene_oam_ready.tif")
        self.assertIn("if exist", command)
        self.assertIn("else (gdal_translate -of COG", command)
        self.assertIn(r'"D:\scene.ecw" "D:\scene_oam_ready.tif"', command)
        self.assertNotIn("RESAMPLING", command)
        self.assertNotIn("-overwrite", command)
        self.assertNotIn("-a_srs", command)
        assigned = build(r"D:\scene.tif", r"D:\scene_ready.tif", "32751")
        self.assertIn("-a_srs EPSG:32751", assigned)
        self.assertNotIn("-s_srs", assigned)
        with self.assertRaisesRegex(ValueError, "differ from the source"):
            build(r"D:\scene.tif", r"d:\SCENE.tif")
        with self.assertRaisesRegex(ValueError, "numeric EPSG"):
            build(r"D:\scene.tif", r"D:\scene_ready.tif", "EPSG:4326")

    def test_missing_geotransform_blocks_oam_handoff_validation(self):
        info = self.sample_info()
        info.pop("geoTransform")
        result = self.helpers["validate_local_oam_raster"](info, "visual", 1024)
        check = next(item for item in result["checks"] if item["name"] == "Affine georeferencing")
        self.assertEqual(check["status"], "FAIL")


if __name__ == "__main__":
    unittest.main()
