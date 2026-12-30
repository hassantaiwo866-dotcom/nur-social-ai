import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

import carousel_renderer
import nur_generator
from campaign_plan import make_template
from pipeline import campaign_readiness_report


class RendererTests(unittest.TestCase):
    def test_poster_and_carousel_render_real_png_files(self):
        with tempfile.TemporaryDirectory() as folder:
            poster = carousel_renderer.render_format_package(
                format_name="single_poster",
                slides=["Choose one small act of honesty today."],
                output_dir=Path(folder) / "poster",
                title="Begin with one truth",
            )
            self.assertEqual(len(poster["slides"]), 1)
            self.assertEqual(poster["dimensions"], {"width": 1080, "height": 1350})
            self.assertTrue(poster["manual_review_required"])
            self.assertFalse(poster["publishing_connected"])
            with Image.open(poster["slides"][0]["path"]) as image:
                self.assertEqual(image.size, (1080, 1350))
            carousel = carousel_renderer.render_format_package(
                format_name="carousel",
                slides=[
                    "Notice the habit without judging yourself.",
                    "Replace the late scroll with one grounded action.",
                ],
                output_dir=Path(folder) / "carousel",
                title="A quiet reset",
            )
            self.assertEqual(len(carousel["slides"]), 2)
            self.assertTrue(all(Path(item["path"]).is_file() for item in carousel["slides"]))
            manifest = json.loads(
                (Path(folder) / "carousel" / "carousel_manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest, carousel)

    def test_story_dimensions_and_invalid_slide_counts(self):
        with tempfile.TemporaryDirectory() as folder:
            story = carousel_renderer.render_format_package(
                format_name="story",
                slides=["Small steps, repeated, become a life."],
                output_dir=Path(folder) / "story",
            )
            self.assertEqual(story["dimensions"], {"width": 1080, "height": 1920})
            with self.assertRaisesRegex(ValueError, "requires 2–10 slides"):
                carousel_renderer.render_format_package(
                    format_name="carousel", slides=["Only one"], output_dir=folder
                )
            with self.assertRaisesRegex(ValueError, "Unsupported render format"):
                carousel_renderer.render_format_package(
                    format_name="unknown", slides=["Only one"], output_dir=folder
                )

    def test_unapproved_copy_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(Exception):
                carousel_renderer.render_format_package(
                    format_name="single_poster",
                    slides=["You are broken; fix yourself now."],
                    output_dir=folder,
                )


class PipelineReadinessTests(unittest.TestCase):
    def test_template_plan_is_ready_for_supported_renderers(self):
        report = campaign_readiness_report(make_template())
        self.assertEqual(report["status"], "ready")
        self.assertEqual(report["days"], 30)
        self.assertEqual(report["unsupported"], [])
        self.assertEqual(report["incomplete"], [])
        self.assertFalse(report["publishing_connected"])

    def test_unsupported_post_type_and_platform_are_blocked_not_faked(self):
        plan = make_template()
        plan["days"][0]["post_type"] = "founder_note"
        report = campaign_readiness_report(plan)
        self.assertEqual(report["status"], "blocked")
        fields = {(item["day"], item["field"]) for item in report["unsupported"]}
        self.assertIn((1, "post_type"), fields)
        second = make_template()
        second["days"][1]["platforms"] = ["unsupported_network"]
        second_report = campaign_readiness_report(second)
        self.assertEqual(second_report["status"], "blocked")
        self.assertIn("unsupported platform", second_report["validation_error"])

    def test_persistent_workspace_is_reused_and_ephemeral_is_cleaned(self):
        with tempfile.TemporaryDirectory() as folder:
            persistent = Path(folder) / "media"
            with patch.dict(os.environ, {"NUR_WORKDIR": str(persistent)}):
                path, handle = nur_generator.persistent_workspace()
                self.assertEqual(path, persistent)
                self.assertTrue(path.is_dir())
                self.assertIsNone(handle)
            with patch.dict(os.environ, {"NUR_WORKDIR": ""}):
                path, handle = nur_generator.persistent_workspace()
                self.assertTrue(path.is_dir())
                self.assertIsNotNone(handle)
                marker = path / "marker.txt"
                marker.write_text("temp", encoding="utf-8")
                handle.cleanup()
                self.assertFalse(marker.exists())


if __name__ == "__main__":
    unittest.main()
