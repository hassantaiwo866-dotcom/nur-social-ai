import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from duration_policy import (
    MAX_SPEEDUP,
    apply_voice_tempo,
    plan_voice_tempo,
    total_timeline_duration,
)


class DurationPolicyTests(unittest.TestCase):
    def test_timeline_matches_four_scene_join_formula(self):
        spoken = [7.5, 7.5, 7.5, 7.5]
        self.assertAlmostEqual(
            total_timeline_duration(spoken, 2.5),
            (7.5 + 0.6) * 4 + (2.5 + 1.2) - 4 * 0.35,
        )

    def test_production_length_gets_bounded_natural_tempo_without_clipping(self):
        # Reproduces the measured 32.70s production run (30.7s narration + 2.0s padding).
        decision = plan_voice_tempo([7.7, 7.7, 7.7, 7.6], 3.0)
        self.assertTrue(decision["feasible"])
        self.assertTrue(decision["adjusted"])
        self.assertGreater(decision["tempo"], 1.0)
        self.assertLessEqual(decision["tempo"], MAX_SPEEDUP)
        self.assertGreaterEqual(decision["planned_duration"], 20.0)
        self.assertLessEqual(decision["planned_duration"], 30.0)
        self.assertFalse(plan_voice_tempo([5.0, 5.0, 5.0, 5.0], 2.0)["adjusted"])

    def test_infeasible_overlong_script_fails_closed(self):
        decision = plan_voice_tempo([15.0, 15.0, 15.0, 15.0], 4.0)
        self.assertFalse(decision["feasible"])
        self.assertIsNone(decision["tempo"])
        self.assertIn("Shorten the script", decision["reason"])

    def test_too_short_script_fails_closed(self):
        decision = plan_voice_tempo([2.0, 2.0, 2.0, 2.0], 1.0)
        self.assertFalse(decision["feasible"])
        self.assertIn("too short", decision["reason"])

    def test_invalid_durations_rejected(self):
        with self.assertRaisesRegex(ValueError, "finite positive"):
            plan_voice_tempo([0, 5.0, 5.0, 5.0], 2.0)
        with self.assertRaisesRegex(ValueError, "finite positive"):
            plan_voice_tempo([5.0] * 4, float("nan"))

    def test_apply_voice_tempo_rejects_unplanned_speed_ranges(self):
        for tempo in (0.89, 1.2501, float("nan"), float("inf")):
            with self.subTest(tempo=tempo):
                with self.assertRaisesRegex(ValueError, "Voice tempo must be"):
                    apply_voice_tempo("input.mp3", "output.mp3", tempo)

    @patch("duration_policy.subprocess.run")
    def test_apply_voice_tempo_uses_ffmpeg_atempo(self, run):
        run.return_value.returncode = 0
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "voice.mp3"
            source.write_bytes(b"audio")
            (Path(directory) / "adjusted.mp3").write_bytes(b"adjusted")
            result = apply_voice_tempo(source, Path(directory) / "adjusted.mp3", 1.125)
            self.assertEqual(result.name, "adjusted.mp3")
        command = run.call_args.args[0]
        self.assertIn("atempo=1.1250", command)
        self.assertNotIn("-t", command)
        self.assertEqual(command[0], "ffmpeg")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "ffmpeg not installed")
    def test_real_ffmpeg_tempo_preserves_full_speech_duration(self):
        from nur_generator import probe_duration

        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "sine.mp3"
            destination = Path(directory) / "faster.mp3"
            subprocess.run(
                ["ffmpeg", "-y", "-f", "lavfi", "-i", "sine=frequency=440:duration=4.0",
                 "-c:a", "libmp3lame", "-b:a", "192k", str(source)],
                capture_output=True, check=True,
            )
            apply_voice_tempo(source, destination, 1.25)
            original = probe_duration(source)
            faster = probe_duration(destination)
        self.assertAlmostEqual(original, 4.0, delta=0.15)
        self.assertAlmostEqual(faster, original / 1.25, delta=0.15)

    @patch("duration_policy.subprocess.run")
    def test_apply_voice_tempo_fails_closed_on_ffmpeg_error(self, run):
        run.return_value.returncode = 1
        run.return_value.stderr = "encoder failed"
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "voice.mp3"
            source.write_bytes(b"audio")
            with self.assertRaisesRegex(RuntimeError, "Voice tempo adjustment failed"):
                apply_voice_tempo(source, Path(directory) / "adjusted.mp3", 1.1)


if __name__ == "__main__":
    unittest.main()
