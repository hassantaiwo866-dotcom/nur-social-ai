import random
import unittest

from media_rulebook import (
    BANNED_PATTERNS, PILLARS, POST_TYPES, VERIFIED_FEATURES,
    build_rulebook_metadata, choose_pillar, choose_post_type, validate_content,
)


class MediaRulebookTests(unittest.TestCase):
    def test_pillar_shares_sum_to_one_hundred(self):
        self.assertEqual(sum(item["share"] for item in PILLARS), 100)

    def test_weighted_pillar_selection_returns_known_pillar(self):
        selected = choose_pillar(random.Random(7))
        self.assertIn(selected["id"], {item["id"] for item in PILLARS})

    def test_renderer_only_selects_supported_post_type(self):
        self.assertEqual(choose_post_type(random.Random(1)), "short_video")
        with self.assertRaisesRegex(ValueError, "No supported post type"):
            choose_post_type(random.Random(1), supported=())

    def test_metadata_records_assumptions_and_format(self):
        result = build_rulebook_metadata(PILLARS[0], "short_video")
        self.assertEqual(result["version"], "1.0")
        self.assertEqual(result["post_type"], "short_video")
        self.assertEqual(result["format_spec"]["width"], 1080)
        self.assertEqual(result["audience_assumption"], "adults_18_35")

    def test_shaming_and_guarantee_language_is_blocked(self):
        for phrase in ("You are broken", "You are a failure", "Guaranteed recovery", "No excuses"):
            with self.subTest(phrase=phrase):
                with self.assertRaisesRegex(ValueError, "Media rulebook rejected"):
                    validate_content({"video": {"title": phrase}})

    def test_banned_terms_in_image_prompts_are_not_misclassified_as_copy(self):
        # Visual direction is checked by visual QA, not editorial copy matching.
        flags = validate_content({"video": {"title": "Start with one small step"},
                                  "scenes": [{"image_prompt": "a person in a quiet room"}]})
        self.assertIn("human_review_required", flags)

    def test_religious_content_requires_review_and_source(self):
        with self.assertRaisesRegex(ValueError, "religious_content"):
            validate_content({"caption_video": "The Qur'an teaches patience."})

    def test_unverified_product_claim_is_blocked(self):
        with self.assertRaisesRegex(ValueError, "unverified_product_claim"):
            validate_content({"caption_video": "Nūr protects your attention automatically."})

    def test_verified_feature_name_can_be_allowlisted(self):
        flags = validate_content(
            {"caption_video": "Nūr protects your attention with Focus Mode."},
            verified_features=("Focus Mode",),
        )
        self.assertIn("human_review_required", flags)

    def test_empty_feature_allowlist_is_explicit(self):
        self.assertEqual(VERIFIED_FEATURES, ())

    def test_allowlisted_feature_does_not_authorise_other_sentence(self):
        with self.assertRaisesRegex(ValueError, "unverified_product_claim"):
            validate_content(
                {"caption_video": "Nūr Focus Mode helps you plan. Nūr protects every website."},
                verified_features=("Focus Mode",),
            )

    def test_visual_prompt_rejects_explicit_or_triggering_content(self):
        with self.assertRaisesRegex(ValueError, "explicit_or_triggering_visual_prompt"):
            validate_content({"video": {"scenes": [{"image_prompt": "A nude person in a room"}]}})


    def test_supportive_failure_and_weakness_discussion_is_allowed(self):
        examples = (
            "Failure can be part of learning; it does not define your worth.",
            "You may feel weak today, but asking for support is a constructive step.",
            "A moment of weakness does not erase the progress you have made.",
        )
        for copy in examples:
            with self.subTest(copy=copy):
                self.assertIn("human_review_required", validate_content({"caption_video": copy}))

    def test_directly_shaming_weakness_language_is_blocked(self):
        for copy in ("You are weak.", "Weak people never change.", "No excuses."):
            with self.subTest(copy=copy):
                with self.assertRaisesRegex(ValueError, "shaming_language"):
                    validate_content({"caption_video": copy})

    def test_rulebook_diagnostic_identifies_field_without_echoing_copy(self):
        copy = "You are weak and should feel ashamed."
        with self.assertRaises(ValueError) as raised:
            validate_content({"video": {"scenes": [{"voiceover": copy}]}})
        message = str(raised.exception)
        self.assertIn("video.scenes[0].voiceover", message)
        self.assertNotIn(copy, message)

    def test_unrelated_addiction_education_word_is_not_banned_as_a_label(self):
        flags = validate_content({"caption_video": "Understand how addiction affects attention."})
        self.assertIn("human_review_required", flags)

    def test_addict_label_is_blocked_but_addiction_topic_is_allowed(self):
        with self.assertRaisesRegex(ValueError, "stigmatising_label"):
            validate_content({"caption_video": "You are an addict."})
        self.assertIn("human_review_required", validate_content({"caption_video": "Addiction can affect attention."}))


if __name__ == "__main__":
    unittest.main()
