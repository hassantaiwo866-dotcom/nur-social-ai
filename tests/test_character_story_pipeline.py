import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image

import nur_generator as generator
from story_mode import CHARACTER_ID


class CharacterStoryPipelineTests(unittest.TestCase):
    def setUp(self):
        generator.ASSET_ATTRIBUTIONS.clear()

    def test_story_scene_fallback_never_searches_stock(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "",
            "ENABLE_GEMINI_IMAGE_GENERATION": "",
            "PIXABAY_API_KEY": "must-not-be-used",
        }):
            target = Path(folder) / "scene.jpg"
            with patch.object(generator, "search_pixabay_photo") as pixabay, \
                 patch.object(generator, "_search_commons") as commons, \
                 patch.object(generator, "generate_cloudflare_image") as klein:
                result = generator.generate_photo(
                    "He puts his phone away and begins writing at his desk.",
                    540, 960, target, scene={"scene_index": 2},
                    allow_stock=False, allow_cloudflare=False,
                    character_story=True,
                )
            self.assertTrue(result.exists())
            pixabay.assert_not_called()
            commons.assert_not_called()
            klein.assert_not_called()
            self.assertEqual(generator.ASSET_ATTRIBUTIONS[-1]["character_id"], CHARACTER_ID)
            self.assertEqual(generator.ASSET_ATTRIBUTIONS[-1]["media_type"], "original_character_illustration")

    def test_cloudflare_scene_generation_receives_character_reference(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "CLOUDFLARE_ACCOUNT_ID": "test-account",
            "CLOUDFLARE_API_TOKEN": "test-token",
            "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
        }):
            reference = Path(folder) / "character.jpg"
            Image.new("RGB", (384, 384), "#0B5D3B").save(reference)
            generated = Path(folder) / "generated.jpg"
            Image.new("RGB", (768, 1280), "#0B5D3B").save(generated)
            with patch.object(generator, "generate_cloudflare_image", return_value=generated) as klein, \
                 patch.object(generator, "enhance_photo", side_effect=lambda path: path):
                result = generator.generate_photo(
                    "He returns to his desk and writes.",
                    540, 960, Path(folder) / "scene.jpg",
                    scene={"scene_index": 3}, allow_stock=False,
                    reference_images=[reference], character_story=True,
                )
            self.assertEqual(result, generated)
            self.assertEqual(klein.call_args.kwargs["reference_images"], [reference])
            self.assertEqual(klein.call_args.kwargs["width"], 540)
            self.assertEqual(klein.call_args.kwargs["height"], 960)

    def test_strict_ai_mode_fails_instead_of_using_local_art(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "NUR_STRICT_AI_MEDIA": "true",
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "false",
        }):
            with self.assertRaisesRegex(RuntimeError, "Strict AI media mode"):
                generator.generate_photo(
                    "A cinematic scene with a recurring character.",
                    540, 960, Path(folder) / "scene.jpg",
                    allow_stock=False, allow_cloudflare=False,
                    character_story=True,
                )

    def test_strict_scene_set_does_not_fall_back_to_local_art(self):
        with tempfile.TemporaryDirectory() as folder:
            scenes = [{"image_prompt": f"Distinct scene {index}"} for index in range(4)]
            with self.assertRaisesRegex(RuntimeError, "requires a generated character reference"):
                generator.generate_consistent_scene_set(
                    scenes, Path(folder) / "scenes", 540, 960,
                    reference_image=None, conditioned_generator=None,
                    allow_fallback=False,
                )

    def test_poster_does_not_spend_provider_image_request(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
        }):
            with patch.object(generator, "generate_cloudflare_image") as klein:
                result = generator.generate_photo(
                    "A recurring character in a calm room.",
                    540, 675, Path(folder) / "poster.jpg",
                    allow_stock=False, allow_cloudflare=False,
                    character_story=True,
                )
            self.assertTrue(result.exists())
            klein.assert_not_called()


if __name__ == "__main__":
    unittest.main()
