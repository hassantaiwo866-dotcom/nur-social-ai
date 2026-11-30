import json
import tempfile
import unittest
from pathlib import Path

from production_reliability import (
    new_run_manifest, update_stage, record_failure, save_run_manifest,
    sanitize_diagnostic_text,
)


class ProductionReliabilityTests(unittest.TestCase):
    def test_run_manifest_records_stage_progress_without_finishing_run(self):
        manifest = new_run_manifest("test-run")
        update_stage(manifest, "editorial", "completed", "Plan created")
        self.assertEqual(manifest["status"], "running")
        self.assertEqual(manifest["stages"][0]["stage"], "editorial")
        self.assertEqual(manifest["stages"][0]["status"], "completed")

    def test_failure_is_persistable_and_keeps_manual_review_flag(self):
        manifest = new_run_manifest("test-run")
        update_stage(manifest, "render", "started")
        record_failure(manifest, RuntimeError("render failed"))
        self.assertEqual(manifest["status"], "failed")
        self.assertEqual(manifest["error"]["type"], "RuntimeError")
        self.assertTrue(manifest["manual_review_required"])

    def test_manifest_write_is_atomic_and_readable(self):
        manifest = new_run_manifest("test-run")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "run.json"
            save_run_manifest(path, manifest)
            self.assertTrue(path.exists())
            self.assertFalse(path.with_suffix(".json.tmp").exists())
            self.assertEqual(json.loads(path.read_text())["run_id"], "test-run")

    def test_failure_manifest_redacts_common_credentials(self):
        manifest = new_run_manifest("test-run")
        error = RuntimeError(
            "Authorization: Bearer abcdefghijklmnop "
            "GEMINI_API_KEY=AIzaSyDummydummydummy "
            "https://api.telegram.org/bot123456:AASecretToken/sendMessage?token=secretvalue"
        )
        record_failure(manifest, error)
        serialized = json.dumps(manifest)
        for secret in ("abcdefghijklmnop", "AIzaSyDummydummydummy",
                       "123456:AASecretToken", "secretvalue"):
            self.assertNotIn(secret, serialized)
        self.assertIn("[REDACTED]", serialized)

    def test_redacts_provider_api_key_headers_and_query_values(self):
        diagnostic = (
            "x-api-key: headersecretvalue "
            "api_key=querysecretvalue "
            "https://example.test/path?api_key=urlsecretvalue"
        )
        cleaned = sanitize_diagnostic_text(diagnostic)
        for secret in ("headersecretvalue", "querysecretvalue", "urlsecretvalue"):
            self.assertNotIn(secret, cleaned)
        self.assertGreaterEqual(cleaned.count("[REDACTED]"), 3)

    def test_stage_details_are_sanitised_and_bounded(self):
        manifest = new_run_manifest("test-run")
        update_stage(manifest, "provider", "failed", "api_key=verysecretvalue " + "x" * 800)
        details = manifest["stages"][0]["details"]
        self.assertNotIn("verysecretvalue", details)
        self.assertLessEqual(len(details), 500)

    def test_sanitizer_bounds_text(self):
        self.assertEqual(len(sanitize_diagnostic_text("x" * 100, 12)), 12)


if __name__ == "__main__":
    unittest.main()
