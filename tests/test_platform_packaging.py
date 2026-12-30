import json
import tempfile
import unittest
from pathlib import Path

from platform_packaging import (
    PLATFORM_SPECS,
    prepare_platform_package,
    write_platform_packages,
)


def sample_package(*, approved: bool = True, qa_status: str = "passed") -> dict:
    return {
        "topic": "one-small-choice",
        "video_caption": (
            "A difficult moment does not erase your progress. "
            "Pause, notice what you need, and choose one helpful next step.\n\n"
            "#SelfControl #PersonalGrowth #Nūr #SelfControl #SmallSteps #Recovery "
            "#MindfulHabits #Focus #IntentionalLiving #Wellbeing #BuildThePersonYouWantToBecome"
        ),
        "image_caption": "Choose one helpful next step.\n\n#Nūr",
        "qa": {"status": qa_status},
        "human_review": {"decision": "approved" if approved else "pending"},
        "ai_media_disclosure": {"required_if_realistic": True},
    }


class PlatformPackagingTests(unittest.TestCase):
    def test_all_six_platforms_are_manual_only(self):
        package = sample_package()
        for platform in PLATFORM_SPECS:
            with self.subTest(platform=platform):
                result = prepare_platform_package(package, platform)
                self.assertEqual(result["publish_action"], "manual_only")
                self.assertTrue(result["spec"]["manual_only"])
                self.assertFalse(result["publishing_eligible"])
                self.assertFalse(result["publishing_connected"])
                self.assertEqual(result["package_state"], "approved_for_manual_handoff")
                self.assertIn("AI-generated", result["ai_disclosure_text"])

    def test_hashtag_limits_are_enforced(self):
        package = sample_package()
        for platform, spec in PLATFORM_SPECS.items():
            with self.subTest(platform=platform):
                result = prepare_platform_package(package, platform)
                self.assertLessEqual(len(result["hashtags"]), spec["hashtag_limit"])

    def test_reddit_is_text_first_with_subreddit_rules_reminder(self):
        result = prepare_platform_package(sample_package(), "reddit")
        self.assertEqual(result["spec"]["primary_asset"], "nur_post.png")
        self.assertIn("subreddit", " ".join(result["manual_handoff"]).lower())
        self.assertIn("AI-generated", result["caption"])
        self.assertEqual(result["hashtags"], [])

    def test_caption_limit_includes_selected_hashtags(self):
        package = sample_package()
        package["video_caption"] = ("A useful and compassionate next step. " * 100) + " #One #Two #Three"
        for platform, spec in PLATFORM_SPECS.items():
            with self.subTest(platform=platform):
                result = prepare_platform_package(package, platform)
                self.assertLessEqual(len(result["caption"]), spec["caption_limit"])
                self.assertLessEqual(len(result["hashtags"]), spec["hashtag_limit"])
                if platform != "reddit" and result["hashtags"]:
                    self.assertTrue(result["caption"].endswith(" ".join(result["hashtags"])))

    def test_approval_and_qa_gates_fail_closed_by_default(self):
        with self.assertRaisesRegex(ValueError, "founder approval"):
            prepare_platform_package(sample_package(approved=False), "tiktok")
        with self.assertRaisesRegex(ValueError, "passed technical QA"):
            prepare_platform_package(sample_package(qa_status="failed"), "tiktok")
        draft = prepare_platform_package(sample_package(approved=False), "tiktok", allow_draft=True)
        self.assertEqual(draft["package_state"], "draft_for_review_only")
        self.assertFalse(draft["publishing_eligible"])

    def test_write_platform_packages_creates_json_and_handoff(self):
        with tempfile.TemporaryDirectory() as directory:
            files = write_platform_packages(sample_package(), directory)
            names = {path.name for path in files}
            self.assertEqual(len(files), len(PLATFORM_SPECS) + 1)
            self.assertIn("handoff.md", names)
            self.assertIn("reddit.json", names)
            self.assertIn("tiktok.json", names)
            handoff = (Path(directory) / "handoff.md").read_text(encoding="utf-8")
            self.assertIn("Publishing is not connected", handoff)
            written = json.loads((Path(directory) / "instagram.json").read_text(encoding="utf-8"))
            self.assertFalse(written["publishing_eligible"])


if __name__ == "__main__":
    unittest.main()
