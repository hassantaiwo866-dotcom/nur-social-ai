import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import nur_generator as generator
from production_reliability import (
    checkpoint_record,
    checkpoint_valid,
    load_checkpoint,
    sanitize_diagnostic_text,
)


class PipelineResumeTests(unittest.TestCase):
    def test_checkpoint_accepts_only_matching_file_and_inputs(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            checkpoint = root / "checkpoint.json"
            target = root / "scene_0.jpg"
            target.write_bytes(b"original-scene-bytes")
            self.assertFalse(checkpoint_valid(checkpoint, "scene_0", target, inputs_digest="abc"))
            checkpoint_record(checkpoint, "scene_0", target, inputs_digest="abc")
            self.assertTrue(checkpoint_valid(checkpoint, "scene_0", target, inputs_digest="abc"))
            self.assertFalse(checkpoint_valid(checkpoint, "scene_0", target, inputs_digest="different"))
            target.write_bytes(b"tampered-scene-bytes")
            self.assertFalse(checkpoint_valid(checkpoint, "scene_0", target, inputs_digest="abc"))
            checkpoint.write_text("{broken", encoding="utf-8")
            self.assertEqual(load_checkpoint(checkpoint), {"version": 1, "artifacts": {}})

    def test_corrupted_checkpoint_never_reuses_artifact(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            checkpoint = root / "checkpoint.json"
            checkpoint.write_text('{"artifacts": {"scene_0": {"sha256": "bad"}}}', encoding="utf-8")
            target = root / "scene_0.jpg"
            target.write_bytes(b"anything")
            self.assertFalse(checkpoint_valid(checkpoint, "scene_0", target, inputs_digest="abc"))

    def test_edge_tts_429_is_retried_and_sanitised(self):
        secret = "6A5AA1D4EAFF4E9FB37E23D68491D6F4"
        failure = RuntimeError(
            f"429, message='Invalid response status', "
            f"url='wss://api.msedgeservices.com/tts?Ocp-Apim-Subscription-Key={secret}'"
        )
        failure.status = 429
        generator.VOICEOVER_TRACE.clear()
        attempts = {"count": 0}

        async def flaky_save(destination):
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise failure
            Path(destination).write_bytes(b"mp3-bytes")

        fake_communicate = Mock()
        fake_communicate.save = flaky_save
        generator.VOICEOVER_TRACE.clear()
        with patch("nur_generator.edge_tts.Communicate", return_value=fake_communicate), \
             patch("nur_generator.asyncio.sleep", new=lambda _: asyncio.sleep(0)):
            with tempfile.TemporaryDirectory() as folder:
                asyncio.run(generator.make_voiceover("Nūr.", Path(folder) / "voice.mp3",
                                                    attempts=4, base_delay=0.01))
        self.assertEqual(attempts["count"], 3)
        self.assertEqual(generator.VOICEOVER_TRACE[-1]["status"], "success")
        self.assertEqual(generator.VOICEOVER_TRACE[-1]["retry_count"], 2)
        self.assertNotIn(secret, str(generator.VOICEOVER_TRACE))

    def test_edge_tts_exhaustion_fails_closed_without_secret(self):
        secret = "6A5AA1D4EAFF4E9FB37E23D68491D6F4"
        failure = RuntimeError(f"429 Invalid response status Ocp-Apim-Subscription-Key={secret}")
        failure.status = 429
        fake_communicate = Mock()

        async def always_fail(destination):
            raise failure

        fake_communicate.save = always_fail
        generator.VOICEOVER_TRACE.clear()
        with patch("nur_generator.edge_tts.Communicate", return_value=fake_communicate), \
             patch("nur_generator.asyncio.sleep", new=lambda _: asyncio.sleep(0)):
            with tempfile.TemporaryDirectory() as folder:
                with self.assertRaisesRegex(RuntimeError, "after 3 attempts"):
                    asyncio.run(generator.make_voiceover("Nūr.", Path(folder) / "voice.mp3",
                                                        attempts=3, base_delay=0.01))
        self.assertNotIn(secret, str(generator.VOICEOVER_TRACE))
        self.assertEqual(generator.VOICEOVER_TRACE[-1]["quota_state"], "rate_limited")

    def test_inputs_digest_is_stable_across_live_critique_telemetry(self):
        config = {"GEMINI_MODEL": "", "NUR_STRICT_AI_MEDIA": "true"}
        base = {"campaign_day": 1, "video": {"scenes": ["a", "b"]}}
        first = generator.compute_inputs_digest(
            {**base, "editorial_critique": {"latency_ms": 104.7, "model": "openai/gpt-oss-120b", "quality_score": 30}},
            config,
        )
        second = generator.compute_inputs_digest(
            {**base, "editorial_critique": {"latency_ms": 571.4, "model": "gemini-3.8-flash", "quality_score": 28}},
            config,
        )
        self.assertEqual(first, second)
        changed_plan = generator.compute_inputs_digest(
            {**base, "video": {"scenes": ["a", "c"]}}, config,
        )
        changed_config = generator.compute_inputs_digest(base, {**config, "GEMINI_MODEL": "other"})
        self.assertNotEqual(first, changed_plan)
        self.assertNotEqual(first, changed_config)
        with patch("nur_generator.PROMPT_VERSION", generator.PROMPT_VERSION + 1):
            self.assertNotEqual(first, generator.compute_inputs_digest(base, config))

    def test_image_usage_excludes_derived_character_reference_thumbnail(self):
        attributions = [
            {"provider": "Cloudflare Workers AI", "media_type": "ai_generated_image"},
            {"provider": "Cloudflare Workers AI", "media_type": "character_reference"},
            *({"provider": "Cloudflare Workers AI", "media_type": "ai_generated_image"}
              for _ in range(4)),
        ]
        usage = generator.image_usage_summary(
            ["character_reference_raw", "scene_0"], attributions, 5,
        )
        self.assertEqual(usage, {"images_generated": 3, "images_reused": 2, "per_run_cap": 5})

    def test_diagnostic_sanitizer_redacts_subscription_key(self):
        message = "wss://api.msedgeservices.com/tts?Ocp-Apim-Subscription-Key=ABCDEF1234567890&ConnectionId=x"
        cleaned = sanitize_diagnostic_text(message)
        self.assertNotIn("ABCDEF1234567890", cleaned)
        self.assertIn("Ocp-Apim-Subscription-Key=[REDACTED]", cleaned)


if __name__ == "__main__":
    unittest.main()
