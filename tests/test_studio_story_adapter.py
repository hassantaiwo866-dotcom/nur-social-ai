import unittest

from studio_story_adapter import build_python_plan
from story_mode import CHARACTER_DESCRIPTION, apply_original_story_policy


def sample():
    return {
        "title": "Take Back Your Attention",
        "creative_concept": "A human story about noticing distraction and choosing one intentional next step.",
        "audience_insight": "People want more control over their attention without being judged.",
        "visual_language": "Cinematic documentary realism with restrained emerald accents and natural light.",
        "character_bible": CHARACTER_DESCRIPTION,
        "story_arc": "Recognition, tension, a compassionate reframe and one practical action.",
        "scenes": [
            {
                "scene_number": index + 1,
                "beat": beat,
                "duration_seconds": 7,
                "narration": f"Scene {index + 1} narration describes a useful, compassionate next step.",
                "on_screen_text": f"Scene {index + 1}",
                "visual_description": "A grounded human moment in a believable everyday environment with specific action.",
                "image_prompt": f"A cinematic portrait scene showing a distinct action number {index + 1} with realistic lighting.",
                "camera_direction": "Intimate eye-level medium shot with intentional framing.",
                "movement": "A restrained slow camera push that supports the action.",
                "lighting": "Natural directional window light with soft cinematic shadows.",
                "sound_design": "Quiet room tone and a subtle sound cue.",
                "transition": "A clean cinematic cut into the next scene.",
                "continuity_notes": "Preserve the same lead, wardrobe and visual world across the full story.",
            }
            for index, beat in enumerate(("HOOK / OPEN LOOP", "DEVELOPMENT", "RE-HOOK", "PAYOFF"))
        ],
    }


class StudioStoryAdapterTests(unittest.TestCase):
    def test_converts_four_scene_blueprint_to_renderer_contract(self):
        plan = build_python_plan(sample())
        self.assertEqual(len(plan["video"]["scenes"]), 4)
        self.assertEqual(plan["video"]["scenes"][0]["beat"], "HOOK / OPEN LOOP")
        self.assertEqual(plan["video"]["scenes"][3]["beat"], "PAYOFF")
        self.assertIn("Visual language:", plan["video"]["scenes"][0]["image_prompt"])
        self.assertEqual(plan["video"]["scenes"][0]["visual_asset_type"], "original_character_scene")
        self.assertEqual(plan["graphic"]["headline"], "Take Back Your Attention")

    def test_rejects_wrong_scene_count(self):
        blueprint = sample()
        blueprint["scenes"] = blueprint["scenes"][:3]
        with self.assertRaisesRegex(ValueError, "exactly four scenes"):
            build_python_plan(blueprint)

    def test_rejects_conflicting_character_bible(self):
        blueprint = sample()
        blueprint["character_bible"] = "A different adult character with different clothing and face."
        with self.assertRaisesRegex(ValueError, "configured recurring lead"):
            build_python_plan(blueprint)

    def test_rejects_missing_image_prompt(self):
        blueprint = sample()
        blueprint["scenes"][0]["image_prompt"] = ""
        with self.assertRaisesRegex(ValueError, "image_prompt"):
            build_python_plan(blueprint)

    def test_rejects_shaming_language_in_reviewed_storyboard(self):
        blueprint = sample()
        blueprint["scenes"][0]["narration"] = "You are broken and need to change."
        with self.assertRaisesRegex(ValueError, "Media rulebook rejected"):
            build_python_plan(blueprint)

    def test_attaches_rulebook_metadata_to_reviewed_storyboard(self):
        plan = build_python_plan(sample())
        self.assertEqual(plan["rulebook"]["version"], "1.0")
        self.assertTrue(plan["rulebook"]["human_review_required"])

    def test_records_author_provider_for_independent_critique(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {"NUR_STUDIO_AUTHOR_PROVIDER": "groq"}):
            plan = build_python_plan(sample())
        self.assertEqual(plan["rulebook"]["author_provider"], "groq")

    def test_storyboard_negative_constraints_pass_production_validation(self):
        blueprint = sample()
        blueprint["scenes"][0]["image_prompt"] = (
            "Medium close-up of the recurring adult male lead at a desk, "
            "natural window light, 50mm lens, cinematic documentary realism. "
            "Negative constraints: no other people, no woman, no text, no logos, "
            "no watermarks."
        )
        plan = build_python_plan(blueprint)
        validated = apply_original_story_policy(plan["video"])
        self.assertEqual(len(validated["scenes"]), 4)

    def test_storyboard_second_protagonist_still_fails_production_validation(self):
        blueprint = sample()
        blueprint["scenes"][1]["image_prompt"] = (
            "The recurring adult male lead stands beside Ada, who writes in a notebook."
        )
        plan = build_python_plan(blueprint)
        with self.assertRaisesRegex(ValueError, "conflicting character identity"):
            apply_original_story_policy(plan["video"])

    def test_production_plan_preserves_studio_author_provider(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import nur_generator

        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "studio_plan.json"
            with patch.dict("os.environ", {"NUR_STUDIO_AUTHOR_PROVIDER": "gemini"}):
                plan_path.write_text(json.dumps(build_python_plan(sample())), encoding="utf-8")
            with patch.dict("os.environ", {"NUR_STUDIO_PLAN_PATH": str(plan_path)}), \
                    patch.object(nur_generator, "run_second_model_critique",
                                 return_value={"status": "completed", "provider": "groq"}) as critique:
                validated = nur_generator.generate_editorial_plan({}, [])
        self.assertEqual(validated["rulebook"]["author_provider"], "gemini")
        self.assertEqual(validated["rulebook"]["pillar"], "founder_directed")
        self.assertEqual(validated["pillar_label"], "AI-DIRECTED Nūr CAMPAIGN")
        self.assertEqual(validated["rulebook"]["pillar_label"], "AI-DIRECTED Nūr CAMPAIGN")
        self.assertNotIn("NŪR", json.dumps(validated, ensure_ascii=False))
        critique.assert_called_once()
        self.assertEqual(critique.call_args.kwargs["author_provider"], "gemini")


    def test_studio_plan_inputs_digest_is_deterministic_across_processes(self):
        import json
        import random
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import nur_generator

        with tempfile.TemporaryDirectory() as directory:
            plan_path = Path(directory) / "studio_plan.json"
            with patch.dict("os.environ", {"NUR_STUDIO_AUTHOR_PROVIDER": "gemini"}):
                plan_path.write_text(json.dumps(build_python_plan(sample())), encoding="utf-8")
            config = {"GEMINI_MODEL": "", "NUR_STRICT_AI_MEDIA": "true"}
            digests = []
            for seed in (1, 7, 42, 99, 1234):
                random.seed(seed)
                with patch.dict("os.environ", {"NUR_STUDIO_PLAN_PATH": str(plan_path)}), \
                     patch.object(nur_generator, "run_second_model_critique",
                                  return_value={"status": "completed", "provider": "groq"}):
                    plan = nur_generator.generate_editorial_plan({}, [])
                digests.append(nur_generator.compute_inputs_digest(plan, config))
            self.assertEqual(len(set(digests)), 1, f"unstable digests: {digests}")


if __name__ == "__main__":
    unittest.main()
