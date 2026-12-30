import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from schedule_queue import (
    confirm_manual_publish,
    due_entries,
    enqueue,
    load_queue,
    record_approval,
    record_failure,
    recovery_report,
    version_of,
    write_manual_handoff,
)


class ScheduleQueueTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "schedule_queue.json"
        self.now = datetime(2026, 12, 31, 9, 0, tzinfo=timezone.utc)
        self.entry = enqueue(
            self.path, item_id="day-1", item_version="v1",
            planned_time="2026-12-31T09:00:00+01:00", target_platform="instagram",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_enqueue_is_idempotent_for_same_item_version_and_platform(self):
        again = enqueue(
            self.path, item_id="day-1", item_version="v1",
            planned_time="2026-12-31T09:00:00+01:00", target_platform="instagram",
        )
        self.assertEqual(again, self.entry)
        self.assertEqual(len(load_queue(self.path)), 1)
        self.assertFalse(again["publishing_connected"])

    def test_transient_outage_retries_with_bounded_exponential_backoff(self):
        record_approval(self.path, "day-1", "v1", "approved")
        first = record_failure(self.path, "day-1", "v1", "instagram",
                               "HTTP 503 upstream unavailable", status_code=503,
                               now=self.now, base_backoff_seconds=60)
        self.assertEqual(first["status"], "retrying")
        self.assertEqual(first["last_error_category"], "outage")
        self.assertEqual(due_entries(self.path, self.now), [])
        later = self.now + timedelta(seconds=60)
        self.assertEqual([e["item_id"] for e in due_entries(self.path, later)], ["day-1"])
        second = record_failure(self.path, "day-1", "v1", "instagram",
                                "HTTP 429 rate limit", status_code=429,
                                now=later, base_backoff_seconds=60)
        self.assertEqual(second["status"], "retrying")
        self.assertEqual(second["next_attempt_at"], (later + timedelta(seconds=120)).isoformat())
        terminal = record_failure(self.path, "day-1", "v1", "instagram",
                                  "HTTP 503 upstream unavailable", status_code=503,
                                  now=later + timedelta(seconds=120), base_backoff_seconds=60)
        self.assertEqual(terminal["status"], "terminal_failed")
        self.assertEqual(recovery_report(self.path)["by_status"]["terminal_failed"], 1)

    def test_quota_validation_permission_and_credential_errors_are_terminal(self):
        record_approval(self.path, "day-1", "v1", "approved")
        for status, detail in ((403, "Daily limit for inference exceeded"),
                               (422, "invalid payload"),
                               (401, "invalid api key"),
                               (403, "permission denied")):
            with self.subTest(status=status, detail=detail):
                enqueue(self.path, item_id=f"item-{status}-{len(detail)}", item_version="v1",
                        planned_time="2026-12-31T09:00:00+01:00", target_platform="tiktok",
                        approval_state="approved")
                result = record_failure(self.path, f"item-{status}-{len(detail)}", "v1", "tiktok",
                                        detail, status_code=status, now=self.now)
                self.assertEqual(result["status"], "terminal_failed")

    def test_rejected_review_never_retries_or_publishes(self):
        result = record_failure(self.path, "day-1", "v1", "instagram",
                                "HTTP 503 outage", status_code=503, now=self.now)
        self.assertEqual(result["status"], "stopped")
        self.assertEqual(result["last_error_category"], "not_approved")
        with self.assertRaisesRegex(ValueError, "without human review approval"):
            confirm_manual_publish(self.path, "day-1", "v1", "instagram", operator_confirmed=True)

    def test_approval_does_not_publish_and_manual_confirm_is_operator_entered(self):
        record_approval(self.path, "day-1", "v1", "approved")
        self.assertEqual(load_queue(self.path)[0]["status"], "handoff_ready")
        with self.assertRaisesRegex(ValueError, "explicit operator confirmation"):
            confirm_manual_publish(self.path, "day-1", "v1", "instagram", operator_confirmed=False)
        confirmed = confirm_manual_publish(self.path, "day-1", "v1", "instagram", operator_confirmed=True)
        self.assertEqual(confirmed["status"], "published_manual_confirmed")
        self.assertFalse(confirmed["publishing_connected"])

    def test_manual_handoff_contains_copy_disclosure_and_status(self):
        target = Path(self.temp.name) / "handoff.md"
        write_manual_handoff(
            {"video_caption": "Choose one small step. #Nūr",
             "ai_media_disclosure": {"status": "pending_human_confirmation"}},
            "reddit",
            {"poster": "output/nur_post.png"},
            target,
        )
        text = target.read_text(encoding="utf-8")
        self.assertIn("publishing is NOT connected", text)
        self.assertIn("Reddit is text-first and always manual", text)
        self.assertIn("Choose one small step. #Nūr", text)
        self.assertEqual(version_of({"a": 1, "b": 2}), version_of({"b": 2, "a": 1}))


if __name__ == "__main__":
    unittest.main()
