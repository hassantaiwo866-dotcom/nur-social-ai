import tempfile
import unittest
from pathlib import Path
from PIL import Image
from visual_checks import inspect_generated_scenes


class VisualChecksTests(unittest.TestCase):
    def test_valid_portrait_image_passes_technical_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"scene.png"
            Image.new("RGB",(1080,1920),(100,120,110)).save(path)
            result=inspect_generated_scenes([path])
            self.assertEqual(result["status"],"technical_checks_passed")
            self.assertTrue(result["manual_review_required"])

    def test_missing_image_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            result=inspect_generated_scenes([Path(folder)/"missing.png"])
            self.assertEqual(result["status"],"failed")
            self.assertIn("scene_1_missing",result["failures"])

    def test_extreme_exposure_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"blank.png"
            Image.new("RGB",(1080,1920),(255,255,255)).save(path)
            result=inspect_generated_scenes([path])
            self.assertEqual(result["status"],"failed")
            self.assertIn("scene_1_extreme_exposure",result["failures"])

    def test_visual_check_does_not_claim_anatomy_validation(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"scene.png"
            Image.new("RGB",(1080,1920),(100,120,110)).save(path)
            result=inspect_generated_scenes([path])
            self.assertTrue(any("fused fingers" in item for item in result["limitations"]))


if __name__=="__main__":
    unittest.main()
