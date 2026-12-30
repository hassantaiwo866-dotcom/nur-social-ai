import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import resume_proof
from production_reliability import checkpoint_record


class ResumeProofTests(unittest.TestCase):
    def test_checkpoint_ready_requires_recorded_artifacts_on_disk(self):
        with tempfile.TemporaryDirectory() as folder:
            media = Path(folder)
            checkpoint = media / "checkpoint.json"
            ref = media / "character_reference_raw.png"
            scene = media / "scene_0.jpg"
            ref.write_bytes(b"ref")
            scene.write_bytes(b"scene")
            checkpoint_record(checkpoint, "character_reference_raw", ref, inputs_digest="abc")
            ready, present = resume_proof._checkpoint_ready(checkpoint, media)
            self.assertFalse(ready)
            self.assertEqual(present, ["character_reference_raw"])
            checkpoint_record(checkpoint, "scene_0", scene, inputs_digest="abc")
            ready, present = resume_proof._checkpoint_ready(checkpoint, media)
            self.assertTrue(ready)
            self.assertEqual(present, ["character_reference_raw", "scene_0"])
            scene.write_bytes(b"tampered")
            ready, _ = resume_proof._checkpoint_ready(checkpoint, media)
            self.assertFalse(ready)

    def test_checkpoint_ready_finds_scene_artifacts_in_nested_workspace(self):
        with tempfile.TemporaryDirectory() as folder:
            media = Path(folder)
            scenes = media / "story_scenes"
            scenes.mkdir()
            checkpoint = media / "checkpoint.json"
            ref = media / "character_reference_raw.png"
            scene = scenes / "scene_0.jpg"
            ref.write_bytes(b"ref")
            scene.write_bytes(b"scene")
            checkpoint_record(checkpoint, "character_reference_raw", ref, inputs_digest="abc")
            self.assertFalse(resume_proof._checkpoint_ready(checkpoint, media)[0])
            checkpoint_record(checkpoint, "scene_0", scene, inputs_digest="abc")
            ready, present = resume_proof._checkpoint_ready(checkpoint, media)
            self.assertTrue(ready)
            self.assertEqual(present, ["character_reference_raw", "scene_0"])

    def test_resume_proof_verifies_reused_artifacts_and_qa(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            media = root / "media"
            media.mkdir()
            checkpoint = media / "checkpoint.json"
            ref = media / "character_reference_raw.png"
            scene = media / "scene_0.jpg"
            ref.write_bytes(b"ref")
            scene.write_bytes(b"scene")
            checkpoint_record(checkpoint, "character_reference_raw", ref, inputs_digest="digest")
            checkpoint_record(checkpoint, "scene_0", scene, inputs_digest="digest")

            fake_first = Mock()
            fake_first.poll.return_value = None
            fake_first.returncode = -15
            fake_first.terminate = Mock(side_effect=lambda: setattr(fake_first, "poll", Mock(return_value=-15)))
            fake_first.wait = Mock(return_value=-15)

            def fake_popen(*args, **kwargs):
                kwargs["stdout"].write("interrupted after checkpoints\n")
                return fake_first

            def fake_run(*args, **kwargs):
                kwargs["stdout"].write("resumed successfully\n")
                output = root / "output"
                output.mkdir(exist_ok=True)
                (output / "production_run.json").write_text(json.dumps({
                    "status": "completed",
                    "reused_artifacts": ["character_reference_raw", "scene_0"],
                    "image_usage": {"images_reused": 2, "images_generated": 3, "per_run_cap": 5},
                    "inputs": {"inputs_digest": "digest"},
                    "provider_trace": [{"adapter": "cloudflare_klein", "status": "reused"}],
                }), encoding="utf-8")
                (output / "latest_post.json").write_text(json.dumps({
                    "qa": {"status": "passed"},
                }), encoding="utf-8")
                return Mock(returncode=0)

            env = {"NUR_STUDIO_PLAN_PATH": str(root / "studio_plan.json")}
            with patch("resume_proof.ROOT", root), \
                 patch("resume_proof.subprocess.Popen", side_effect=fake_popen), \
                 patch("resume_proof.subprocess.run", side_effect=fake_run):
                report = resume_proof.run_resume_proof(
                    workdir=root, poll_timeout=5, resume_timeout=5, environment=env,
                )
            self.assertEqual(report["status"], "passed")
            self.assertEqual(report["first_run"]["interrupt_reason"], "checkpoint_threshold_reached")
            self.assertEqual(report["reused_artifacts"], ["character_reference_raw", "scene_0"])
            self.assertEqual(report["image_usage"]["images_reused"], 2)
            self.assertEqual(report["qa_status"], "passed")
            self.assertFalse(report["publishing_connected"])
            self.assertFalse(report["secrets_exposed"])
            self.assertTrue((root / "interrupted_checkpoint.json").is_file())
            self.assertTrue((root / "interrupted_run.log").is_file())
            self.assertTrue((root / "resumed_run.log").is_file())


if __name__ == "__main__":
    unittest.main()
