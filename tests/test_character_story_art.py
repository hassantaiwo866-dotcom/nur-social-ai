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

    def test_scene_set_falls_back_all_four_scenes_if_one_reference_call_fails(self):
        from character_story_art import generate_consistent_scene_set
        with tempfile.TemporaryDirectory() as folder:
            scenes = [{"image_prompt": f"Scene {index} at a desk"} for index in range(4)]
            calls = []
            def generate(scene, index, destination, reference):
                calls.append(index)
                if index == 2:
                    raise RuntimeError("provider unavailable")
                Image.new("RGB", (540, 960), "#0B5D3B").save(destination)
                return destination
            reference = Path(folder) / "reference.jpg"
            Image.new("RGB", (384, 384)).save(reference)
            result = generate_consistent_scene_set(
                scenes, Path(folder) / "set", 540, 960,
                reference_image=reference, conditioned_generator=generate,
            )
            self.assertEqual(result["source"], "local_illustration")
            self.assertEqual(result["fallback_reason"], "RuntimeError")
            self.assertEqual(len(result["images"]), 4)
            self.assertTrue(all(path.is_file() for path in result["images"]))
            self.assertEqual(calls, [0, 1, 2])

    def test_character_identity_is_stable_and_nonempty(self):
        self.assertEqual(CHARACTER_ID, "nur_lead_01")
        self.assertGreater(len(CHARACTER_DESCRIPTION), 100)


if __name__ == "__main__":
    unittest.main()
