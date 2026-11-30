from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app.py"


class LocalImageryWorkflowTests(unittest.TestCase):
    def test_local_preparation_does_not_depend_on_server_side_gdal(self):
        source = SOURCE.read_text(encoding="utf-8")
        ast.parse(source, filename="app.py")
        self.assertIn('options=["Discover & map", "Local preparation"]', source)
        self.assertIn('if active_workflow == "Local preparation":', source)
        self.assertIn("build_osgeo4w_commands(source_value)", source)
        self.assertIn("gdalinfo --version", source)
        self.assertIn("gdalinfo --format COG", source)
        self.assertIn("osgeo4w_gdalinfo_report", source)
        self.assertNotIn("find_gdal_tools()", source)
        self.assertNotIn("from local_processing import", source)
        self.assertNotIn("GDAL executables were not found automatically", source)

    def test_oam_handoff_is_direct_and_keeps_local_path_private(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn('st.link_button("Open OAM uploader", OAM_UPLOAD_URL)', source)
        self.assertNotIn("local_oam_metadata_form", source)
        self.assertNotIn("build_oam_local_prefill_url", source)
        self.assertIn("No local path, source_url, credentials", source)

    def test_local_cog_is_optional_and_no_legacy_zstd_command_is_exposed(self):
        source = SOURCE.read_text(encoding="utf-8")
        self.assertIn("Optional: create a local COG copy (not required by OAM)", source)
        self.assertIn("A prebuilt COG is not required", source)
        self.assertNotIn("COMPRESS=ZSTD", source)
        self.assertNotIn("ZSTD_LEVEL=12", source)


if __name__ == "__main__":
    unittest.main()
