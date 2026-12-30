import unittest

from story_mode import (
    CHARACTER_DESCRIPTION,
    CHARACTER_ID,
    apply_original_story_policy,
    find_character_identity_conflict,
    normalize_character_wardrobe_prompt,
)


class OriginalStoryPolicyTests(unittest.TestCase):
    def make_video(self):
        return {"scenes": [
            {"image_prompt": "He pauses beside a window.", "visual_asset_type": "stock_footage"},
            {"image_prompt": "He puts his phone away.", "visual_asset_type": "stock_video"},
            {"image_prompt": "He writes in a notebook."},
            {"image_prompt": "He returns to his work."},
        ]}

    def test_story_mode_forces_original_only_source_policy(self):
        video = apply_original_story_policy(self.make_video())
        self.assertEqual(video["story_mode"], "original_character_story")
        self.assertEqual(video["visual_source_policy"], "original_only")
        self.assertTrue(all(
            scene["visual_asset_type"] == "original_character_scene"
            for scene in video["scenes"]
        ))

    def test_all_scenes_share_stable_character_identity(self):
        video = apply_original_story_policy(self.make_video())
        self.assertEqual(video["character"]["character_id"], CHARACTER_ID)
        self.assertEqual(video["character"]["description"], CHARACTER_DESCRIPTION)
        self.assertTrue(all(
            scene["character_id"] == CHARACTER_ID
            and CHARACTER_DESCRIPTION in scene["image_prompt"]
            for scene in video["scenes"]
        ))

    def test_scene_directions_vary_while_character_identity_stays_fixed(self):
        video = apply_original_story_policy(self.make_video())
        scenes = video["scenes"]
        self.assertEqual(len({scene["composition"] for scene in scenes}), 4)
        self.assertTrue(all(scene["character_direction"] == CHARACTER_DESCRIPTION for scene in scenes))
        self.assertTrue(all(scene["visual_asset_type"] == "original_character_scene" for scene in scenes))

    def test_policy_is_idempotent(self):
        video = self.make_video()
        once = apply_original_story_policy(video)
        prompts = [scene["image_prompt"] for scene in once["scenes"]]
        twice = apply_original_story_policy(once)
        self.assertEqual(prompts, [scene["image_prompt"] for scene in twice["scenes"]])


    def test_rejects_named_second_protagonist(self):
        video = self.make_video()
        video["scenes"][0]["image_prompt"] = "Ada walks into the room and opens a notebook."
        with self.assertRaisesRegex(ValueError, "conflicting character identity"):
            apply_original_story_policy(video)

    def test_rejects_gendered_second_protagonist(self):
        video = self.make_video()
        video["scenes"][1]["image_prompt"] = "A woman puts her phone away."
        with self.assertRaisesRegex(ValueError, "conflicting character identity"):
            apply_original_story_policy(video)

    def test_rejects_named_character_reference_inside_scene_description(self):
        video = self.make_video()
        video["scenes"][2]["image_prompt"] = "The recurring lead stands beside Ada, who writes in a notebook."
        with self.assertRaisesRegex(ValueError, "conflicting character identity"):
            apply_original_story_policy(video)

    def test_conflicting_wardrobe_phrase_is_normalized(self):
        prompt = "The lead wears a navy-blue linen shirt while writing at a desk."
        normalized = normalize_character_wardrobe_prompt(prompt)
        self.assertNotIn("navy-blue linen shirt", normalized)
        self.assertIn("wearing the established canonical outfit", normalized)

    def test_original_story_policy_removes_wardrobe_variants_before_canonical_identity(self):
        video = self.make_video()
        video["scenes"][1]["image_prompt"] = "The lead wears a navy-blue linen shirt and puts his phone away."
        result = apply_original_story_policy(video)
        prompt = result["scenes"][1]["image_prompt"]
        self.assertNotIn("navy-blue linen shirt", prompt)
        self.assertIn(CHARACTER_DESCRIPTION, prompt)
    def test_identity_conflict_helper_accepts_neutral_action(self):
        self.assertIsNone(find_character_identity_conflict("The lead puts his phone away."))

    def test_negative_constraints_do_not_trigger_identity_false_positive(self):
        prompts = (
            "Medium close-up of the recurring adult male lead at a desk. "
            "Negative constraints: no other people, no woman, no text, no logos.",
            "No woman should appear beside the lead. Only the recurring adult man is present.",
            "Do not show her face; the recurring lead writes in a notebook.",
            "Avoid another character, no girls, no female lead, no watermarks.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt[:60]):
                self.assertIsNone(find_character_identity_conflict(prompt))

    def test_production_vocabulary_is_not_mistaken_for_a_second_character(self):
        prompts = (
            "The lead stands near Natural window light and opens a notebook.",
            "Lighting is soft and directional. The lead pauses beside the desk.",
            "Camera is eye level. Wardrobe is consistent across the story.",
            "The lead reaches for his phone at 1am. This is the moment he pauses.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt[:60]):
                self.assertIsNone(find_character_identity_conflict(prompt))

    def test_genuine_second_character_is_still_rejected(self):
        prompts = (
            "The lead stands beside a woman in a red coat.",
            "She opens a notebook beside the lead.",
            "Named Maya enters the room.",
            "Nadia is standing by the window.",
        )
        for prompt in prompts:
            with self.subTest(prompt=prompt[:60]):
                self.assertRegex(
                    find_character_identity_conflict(prompt) or "",
                    "conflicting character identity",
                )

    def test_wardrobe_variants_are_normalized_even_when_canonical_brief_is_present(self):
        prompt = (
            f"{CHARACTER_DESCRIPTION} Scene action: "
            "The lead wears a navy-blue linen shirt while writing at a desk."
        )
        result = apply_original_story_policy({"scenes": [{"image_prompt": prompt}]})
        final = result["scenes"][0]["image_prompt"]
        self.assertIn(CHARACTER_DESCRIPTION, final)
        self.assertNotIn("navy-blue linen shirt", final)
        self.assertIn("wearing the established canonical outfit", final)

    def test_invalid_video_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "video must be an object"):
            apply_original_story_policy(None)


if __name__ == "__main__":
    unittest.main()
