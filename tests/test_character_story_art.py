import tempfile
import unittest
from pathlib import Path
from PIL import Image

from character_story_art import (
    CHARACTER_ID, CHARACTER_DESCRIPTION, make_reference_thumbnail,
    reference_fingerprint, render_character_scene,
)


class CharacterStoryArtTests(unittest.TestCase):
    def test_character_scenes_are_original_and_render_vertical(self):
        with tempfile.TemporaryDirectory() as folder:
            paths = [
                render_character_scene("He puts his phone away at night", 540, 960,
                                        Path(folder) / "one.jpg", scene_index=0),
                render_character_scene("He writes in a notebook at his desk", 540, 960,
                                        Path(folder) / "two.jpg", scene_index=1),
            ]
            for path in paths:
                with Image.open(path) as image:
                    self.assertEqual(image.size, (540, 960))
                    self.assertEqual(image.format, "JPEG")
            self.assertNotEqual(paths[0].read_bytes(), paths[1].read_bytes())

    def test_reference_thumbnail_is_under_cloudflare_limit(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source.jpg"
            target = Path(folder) / "reference.jpg"
            Image.new("RGB", (1024, 1024), "#0B5D3B").save(source)
            make_reference_thumbnail(source, target)
            with Image.open(target) as image:
                self.assertLess(image.width, 512)
                self.assertLess(image.height, 512)
            self.assertEqual(len(reference_fingerprint(target)), 64)

    def test_character_identity_is_stable_and_nonempty(self):
        self.assertEqual(CHARACTER_ID, "nur_lead_01")
        self.assertGreater(len(CHARACTER_DESCRIPTION), 100)


if __name__ == "__main__":
    unittest.main()
