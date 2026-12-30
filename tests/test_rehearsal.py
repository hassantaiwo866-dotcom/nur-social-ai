import json
import tempfile
import unittest
from pathlib import Path

from campaign_plan import make_template
from rehearsal import (
    continuity_metadata_check,
    planned_schedule,
    run_rehearsal,
    strict_environment_checklist,
    write_rehearsal_report,
)


def full_submission(decision: str = "approved", reason: str = "") -> dict:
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
    }


class RehearsalTests(unittest.TestCase):
    def setUp(self):
        self.plan = make_template()

    def test_day1_environment_schedule_and_manual_drafts(self):
        env = {
            "GEMINI_API_KEY": "placeholder", "GROQ_API_KEY": "placeholder",
            "CLOUDFLARE_ACCOUNT_ID": "placeholder", "CLOUDFLARE_API_TOKEN": "placeholder",
            "CLOUDFLARE_FREE_PLAN_CONFIRMED": "yes",
            "ENABLE_CLOUDFLARE_IMAGE_GENERATION": "true",
            "CLOUDFLARE_MAX_IMAGES_PER_RUN": "5",
            "NUR_STRICT_AI_MEDIA": "true", "NUR_FREE_ONLY": "true",
        }
        checklist = strict_environment_checklist(env)
        self.assertTrue(all(checklist["credentials_present"].values()))
        self.assertTrue(all(checklist["expected_settings"].values()))
        self.assertTrue(checklist["ready_for_strict_ai_run"])
        self.assertFalse(checklist["secrets_exposed"])
        incomplete = strict_environment_checklist({"NUR_STRICT_AI_MEDIA": "true"})
        self.assertFalse(incomplete["ready_for_strict_ai_run"])
        schedule = planned_schedule(self.plan)
        self.assertEqual(len(schedule["days"]), 30)
        self.assertFalse(schedule["scheduling_connected"])
        report = run_rehearsal(1, plan=self.plan, environ=env)
        self.assertEqual(report["status"], "passed")
        blocked = run_rehearsal(1, plan=self.plan, environ={})
        self.assertEqual(blocked["status"], "attention_required")
        self.assertTrue(set(report["checks"]["manual_packaging"].values()) == {"manual_only"})
        self.assertFalse(report["publishing_connected"])

    def test_day4_continuity_metadata_check(self):
        run = {
            "story_mode": {
                "mode": "original_character_story",
                "visual_source_policy": "original_only",
                "reference_status": "cloudflare_klein_reference_ready",
                "scene_visual_source": "reference_conditioned",
            },
            "asset_attributions": [],
        }
        check = continuity_metadata_check(run)
        self.assertTrue(check["passed"])
        self.assertTrue(check["metadata_only"])
        self.assertFalse(check["visual_quality_certified"])
        report = run_rehearsal(4, plan=self.plan, production_run=run)
        self.assertEqual(report["status"], "passed")
        broken = dict(run, story_mode=dict(run["story_mode"], scene_visual_source="local_illustration"))
        self.assertEqual(run_rehearsal(4, plan=self.plan, production_run=broken)["status"], "attention_required")

    def test_day6_approval_revision_and_ledger(self):
        package = {"topic": "day-six", "video_caption": "Choose one helpful next step. #Nūr",
                   "qa": {"status": "passed"}, "human_review": {"decision": "pending"}}
        with tempfile.TemporaryDirectory() as directory:
            ledger = Path(directory) / "results_ledger.jsonl"
            approved = run_rehearsal(
                6, plan=self.plan, package=package,
                submission=full_submission("approved"), ledger_path=ledger,
            )
            self.assertEqual(approved["checks"]["review_decision"], "approved")
            self.assertFalse(approved["checks"]["regeneration_required"])
            self.assertEqual(approved["checks"]["results_summary"]["manual_publish_confirmed"], 0)
            revised = run_rehearsal(
                6, plan=self.plan, package=package,
                submission=full_submission("needs_revision", "Audio pronunciation needs another take."),
                ledger_path=ledger,
            )
            self.assertEqual(revised["checks"]["review_decision"], "needs_revision")
            self.assertTrue(revised["checks"]["regeneration_required"])
            path = write_rehearsal_report(revised, Path(directory) / "report.json")
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["day"], 6)

    def test_invalid_day_rejected(self):
        with self.assertRaisesRegex(ValueError, "1, 4 or 6"):
            run_rehearsal(2, plan=self.plan)


if __name__ == "__main__":
    unittest.main()
