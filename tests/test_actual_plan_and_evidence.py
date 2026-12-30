import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from campaign_plan import (
    export_day_brief, import_actual_campaign_plan, import_campaign_plan,
    is_actual_campaign_plan,
)
from evidence_proof import (
    learning_evidence, plan_evidence, queue_evidence, review_evidence,
)
from pipeline import campaign_readiness_report
from results_ledger import build_result_entry
from review_workflow import build_regeneration_request


def _sample_actual_plan():
    days = []
    for day in range(1, 31):
        fmt = "video" if day in (1, 4) else ("carousel" if day == 2 else "text")
        days.append({
            "day": day,
            "date": f"2027-01-{day:02d}",
            "working_title": f"Title {day}",
            "pillar": "Understand the habit",
            "audience_problem": "A habit that keeps returning.",
            "core_insight": "The habit may be meeting a need.",
            "format": fmt,
            "platforms": ["TikTok", "Instagram Reels", "YouTube Shorts", "Facebook"]
            if fmt == "video" else ["Instagram", "Facebook"],
            "hook": "New year. Same phone. Same 1am.",
            "key_message": "You're not broken. The habit may be doing a job.",
            "practical_takeaway": "Tonight, name what you were looking for.",
            "cta": "Follow for the next one",
            "faith_specific": False,
            "product_claims": "none",
            "visual_direction": "Man lit by phone in a dark room; clock; he pauses and puts it down",
            "voiceover_required": fmt == "video",
            "estimated_duration_seconds": 25 if fmt == "video" else 0,
            "references": [],
            "production_notes": "Private review only.",
        })
    return days


class ActualPlanImportTests(unittest.TestCase):
    def test_actual_list_schema_is_validated_without_rewriting_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "plan.json"
            raw = json.dumps(_sample_actual_plan(), ensure_ascii=False, indent=2)
            path.write_text(raw, encoding="utf-8")
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            imported = import_campaign_plan(path)
            self.assertTrue(is_actual_campaign_plan(_sample_actual_plan()))
            self.assertEqual(imported["source_sha256"], before)
            self.assertFalse(imported["source_modified"])
            self.assertEqual(imported["days"], 30)
            self.assertEqual(imported["incomplete"], [])
            self.assertEqual(len(imported["unsupported"]), 27)
            self.assertEqual(imported["supported_days"], [1, 2, 4])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), before)
            brief = export_day_brief(imported, 1)
            self.assertEqual(brief["platforms"], ["tiktok", "instagram", "youtube_shorts", "facebook"])
            self.assertEqual(brief["source_platforms"][0], "TikTok")
            self.assertIn("You're not broken", brief["brief"])

    def test_readiness_is_day_specific_but_preserves_full_plan_blockers(self):
        plan = _sample_actual_plan()
        day1 = campaign_readiness_report(plan, day=1)
        day3 = campaign_readiness_report(plan, day=3)
        overall = campaign_readiness_report(plan)
        self.assertEqual(day1["status"], "ready")
        self.assertEqual(day1["overall_status"], "partial")
        self.assertEqual(day3["status"], "blocked")
        self.assertEqual(overall["status"], "blocked")
        self.assertEqual(len(overall["unsupported"]), 27)

    def test_incomplete_records_are_reported_not_silently_fixed(self):
        plan = _sample_actual_plan()
        plan[0]["estimated_duration_seconds"] = 45
        plan[1]["product_claims"] = "Guarantees recovery"
        report = import_actual_campaign_plan(plan)
        fields = {(item["day"], item["field"]) for item in report["incomplete"]}
        self.assertIn((1, "estimated_duration_seconds"), fields)
        self.assertIn((2, "product_claims"), fields)


class EvidenceProofTests(unittest.TestCase):
    def test_plan_evidence_and_review_lifecycle_and_queue_and_learning(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            plan = root / "plan.json"
            plan.write_text(json.dumps(_sample_actual_plan()), encoding="utf-8")
            before = hashlib.sha256(plan.read_bytes()).hexdigest()
            plan_report = plan_evidence(plan=plan, output=root / "plan_evidence.json")
            self.assertEqual(plan_report["status"], "passed")
            self.assertEqual(hashlib.sha256(plan.read_bytes()).hexdigest(), before)

            package = root / "latest_post.json"
            package.write_text(json.dumps({
                "topic": "sample", "qa": {"status": "passed"},
                "human_review": {"decision": "pending"},
            }), encoding="utf-8")
            for decision in ("approved", "needs_revision", "rejected"):
                outcome = review_evidence(
                    package=package, decision=decision,
                    output_dir=root / f"review_{decision}",
                )
                self.assertEqual(outcome["status"], "passed")
                self.assertEqual(outcome["review"]["decision"], decision)
                self.assertFalse(outcome["publishing_connected"])

            queued = queue_evidence(
                plan=plan, day=1, run_id="test-run", output_dir=root / "queue",
            )
            self.assertEqual(queued["status"], "passed")
            for mode in ("mixed", "sparse", "zero"):
                learned = learning_evidence(mode=mode, ledger=root / "ledger.jsonl")
                self.assertEqual(learned["status"], "passed")

    def test_rejected_audit_does_not_auto_regenerate(self):
        submission = {
            "decision": "rejected",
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
            "rejection_reason": "Founder stopped this item.",
        }
        record = build_regeneration_request(
            {"topic": "sample"}, submission,
            {"decision": "rejected", "failed_role_checks": [], "rejection_reason": "Founder stopped this item."},
        )
        self.assertEqual(record["request_type"], "rejection_audit_stopped")
        self.assertTrue(record["constraints"]["stop_item"])
        self.assertFalse(record["constraints"]["auto_regenerate"])

    def test_result_provenance_records_missing_fields_without_inference(self):
        entry = build_result_entry(
            topic="sample", status="manual_publish_confirmed",
            published_on="2027-01-01", platforms=["instagram"],
            metrics={"views": 100},
            content_id="manual-1",
            collection_time="2027-01-02T10:00:00Z",
            measurement_window="24h after manual upload",
            format="short_video",
        )
        self.assertEqual(entry["missing_fields"], [])
        partial = build_result_entry(
            topic="sample", status="manual_publish_confirmed",
            published_on="2027-01-01", platforms=["instagram"],
            metrics={"views": 100},
        )
        self.assertEqual(partial["content_id"], None)
        self.assertIn("content_id", partial["missing_fields"])
        with self.assertRaisesRegex(ValueError, "UTC ISO-8601"):
            build_result_entry(
                topic="sample", status="manual_publish_confirmed",
                published_on="2027-01-01", platforms=["instagram"],
                collection_time="2027-01-02 10:00",
            )


if __name__ == "__main__":
    unittest.main()
