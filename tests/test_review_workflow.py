import json
import tempfile
import unittest
from pathlib import Path

from review_workflow import build_regeneration_request, run_review_workflow


def sample_package() -> dict:
    return {
        "topic": "one-small-choice",
        "video_caption": "Choose one small next step.",
        "qa": {"status": "passed"},
        "human_review": {"decision": "pending"},
    }


def full_submission(decision: str, reason: str = "") -> dict:
    return {
        "decision": decision,
        "scores": {key: 5 for key in ("hook", "message", "script", "visuals", "sound_and_captions", "payoff")},
        "role_checks": {
            role: {item: True for item in checks}
            for role, checks in {
                "engineering": ("dimensions", "duration", "audio", "text_overflow", "internal_labels"),
                "media": ("anatomy", "continuity", "lighting", "pacing", "voice_pronunciation"),
                "marketing": ("hook", "audience_fit", "single_message", "call_to_action"),
                "founder": ("truth", "faith_content", "product_claims", "final_approval"),
            }.items()
        },
        "hard_rules_passed": True,
        "ai_disclosure_confirmed": True,
        "rejection_reason": reason,
        "reviewer_notes": "Human phone review checked captions and narration.",
    }


class ReviewWorkflowTests(unittest.TestCase):
    def test_approved_package_has_no_regeneration_request(self):
        package = sample_package()
        result = build_regeneration_request(
            package, full_submission("approved"),
            {"decision": "approved", "failed_role_checks": [], "rejection_reason": ""},
        )
        self.assertIsNone(result)

    def test_request_changes_creates_bounded_regeneration_request(self):
        submission = full_submission("needs_revision", "Captions clip at the bottom on a phone.")
        submission["role_checks"]["engineering"]["text_overflow"] = False
        submission["role_checks"]["media"]["anatomy"] = False
        with tempfile.TemporaryDirectory() as directory:
            package_path = Path(directory) / "latest_post.json"
            request_path = Path(directory) / "regeneration.json"
            package_path.write_text(json.dumps(sample_package()), encoding="utf-8")
            submission_path = Path(directory) / "submission.json"
            submission_path.write_text(json.dumps(submission), encoding="utf-8")
            outcome = run_review_workflow(package_path, submission_path, request_path)
            self.assertEqual(outcome["review"]["decision"], "needs_revision")
            request = outcome["regeneration"]
            self.assertTrue(request_path.is_file())
            self.assertEqual(json.loads(request_path.read_text(encoding="utf-8")), request)
            self.assertEqual(request["decision"], "needs_revision")
            self.assertIn("caption_and_overlay_revision", request["revision_areas"])
            self.assertIn("visual_revision", request["revision_areas"])
            self.assertTrue(request["constraints"]["strict_ai_and_rulebook_gates_remain_active"])
            self.assertFalse(request["constraints"]["reuse_approved_media"])
            self.assertFalse(request["constraints"]["publishing_eligible"])
            self.assertFalse(request["constraints"]["publishing_connected"])
            package = json.loads(package_path.read_text(encoding="utf-8"))
            self.assertEqual(package["publication_status"], "not_published")
            self.assertTrue(package["review_workflow"]["regeneration_required"])

    def test_rejection_requires_human_reason(self):
        with self.assertRaisesRegex(ValueError, "human-authored reason"):
            build_regeneration_request(
                sample_package(), full_submission("rejected"),
                {"decision": "rejected", "failed_role_checks": [], "rejection_reason": ""},
            )

    def test_approval_still_blocks_publishing(self):
        with tempfile.TemporaryDirectory() as directory:
            package_path = Path(directory) / "latest_post.json"
            package_path.write_text(json.dumps(sample_package()), encoding="utf-8")
            submission_path = Path(directory) / "submission.json"
            submission_path.write_text(json.dumps(full_submission("approved")), encoding="utf-8")
            outcome = run_review_workflow(package_path, submission_path, Path(directory) / "request.json")
            self.assertEqual(outcome["review"]["decision"], "approved")
            self.assertIsNone(outcome["regeneration"])
            self.assertFalse((Path(directory) / "request.json").exists())
            package = json.loads(package_path.read_text(encoding="utf-8"))
            self.assertEqual(package["publication_status"], "not_published")
            self.assertFalse(package["review_workflow"]["publishing_eligible"])


if __name__ == "__main__":
    unittest.main()
