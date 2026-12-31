import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from regeneration_workflow import plan_regeneration, run_regeneration
from review_workflow import run_review_workflow
from tests.test_review_workflow import full_submission, sample_package


def _needs_revision_request(directory: Path, roles: list[str], decision: str = "needs_revision") -> Path:
    submission = full_submission(decision, "Captions clip at the bottom on a phone.")
    submission["revision_areas"] = roles
    package_path = directory / "latest_post.json"
    package_path.write_text(json.dumps(sample_package()), encoding="utf-8")
    submission_path = directory / "submission.json"
    submission_path.write_text(json.dumps(submission), encoding="utf-8")
    request_path = directory / "regeneration.json"
    run_review_workflow(package_path, submission_path, request_path)
    return request_path


class RegenerationWorkflowTests(unittest.TestCase):
    def test_plan_maps_revision_areas_to_minimal_stages(self):
        request = {
            "request_type": "regeneration_required",
            "decision": "needs_revision",
            "reason": "Captions clip on a phone.",
            "revision_areas": ["caption_and_overlay_revision", "technical_revision"],
            "constraints": {"auto_regenerate": False, "stop_item": False},
        }
        plan = plan_regeneration(request)
        self.assertEqual(plan["regenerate_stages"], ["captions_and_packaging"])
        self.assertIn("image_generation", plan["reuse_stages"])
        self.assertIn("voice_and_audio", plan["reuse_stages"])
        self.assertFalse(plan["publishing_eligible"])

    def test_explicit_confirmation_is_mandatory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request = _needs_revision_request(root, ["marketing"], decision="rejected")
            plan = plan_regeneration(json.loads(request.read_text(encoding="utf-8")))
            self.assertTrue(plan["stop_item"])
            with self.assertRaisesRegex(ValueError, "explicit user request"):
                run_regeneration(
                    package_path=root / "latest_post.json", request_path=request,
                    output_dir=root / "versions", confirmation={},
                )
            with self.assertRaisesRegex(ValueError, "explicit founder override"):
                run_regeneration(
                    package_path=root / "latest_post.json", request_path=request,
                    output_dir=root / "versions", confirmation={
                        "explicit_user_request": True, "reason": "Retry", "requested_by": "Founder",
                    },
                )

    def test_targeted_regeneration_renders_files_and_preserves_previous_version(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request = _needs_revision_request(root, ["marketing"])
            source = root / "latest_post.json"
            before = source.read_text(encoding="utf-8")
            confirmation = {
                "explicit_user_request": True,
                "reason": "Move captions into the phone-safe area and re-export formats.",
                "requested_by": "Founder",
            }
            record = run_regeneration(
                package_path=source, request_path=request, output_dir=root / "versions",
                confirmation=confirmation, environment={},
            )
            self.assertEqual(record["status"], "regenerated")
            self.assertEqual(record["previous_version"], "v1")
            self.assertEqual(record["new_version"], "v2")
            self.assertEqual(record["regenerated_stages"], ["captions_and_packaging"])
            self.assertEqual((root / "versions" / "v1" / "latest_post.json").read_text(encoding="utf-8"), before)
            rendered = root / "versions" / "v2" / "rendered_formats"
            for name, size in (("single_poster", (1080, 1350)),
                               ("carousel", (1080, 1350)), ("story", (1080, 1920))):
                files = sorted((rendered / name).glob("*.png"))
                self.assertTrue(files, f"Expected rendered PNGs for {name}")
                for path in files:
                    with Image.open(path) as image:
                        self.assertEqual(image.size, size)
            new_package = json.loads((root / "versions" / "v2" / "latest_post.json").read_text(encoding="utf-8"))
            self.assertEqual(new_package["publication_status"], "not_published")
            self.assertEqual(new_package["review_workflow"]["decision"], "pending")
            self.assertEqual(len(new_package["review_history"]), 1)
            self.assertEqual(new_package["regeneration"]["reason"], confirmation["reason"])
            self.assertFalse(new_package["regeneration"]["publishing_connected"])
            self.assertFalse(record["secrets_exposed"])

            second = run_regeneration(
                package_path=root / "versions" / "v2" / "latest_post.json",
                request_path=request, output_dir=root / "versions",
                confirmation=confirmation, environment={},
            )
            self.assertEqual(second["new_version"], "v3")
            self.assertTrue((root / "versions" / "v2" / "regeneration_record.json").is_file())

    def test_live_visual_stage_blocks_without_checkpoint_or_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            request = _needs_revision_request(root, ["media"])
            confirmation = {
                "explicit_user_request": True,
                "reason": "Fix anatomy in scene two.",
                "requested_by": "Founder",
            }
            record = run_regeneration(
                package_path=root / "latest_post.json", request_path=request,
                output_dir=root / "versions", confirmation=confirmation,
                workdir=root / "missing_workdir", environment={},
            )
            self.assertEqual(record["status"], "blocked")
            self.assertEqual(record["regenerated_stages"], ["image_generation"])
            self.assertEqual(record["stage_results"]["image_generation"]["status"], "blocked")
            self.assertEqual(record["stage_results"]["image_generation"]["live_provider_calls"], 0)
            self.assertFalse(record["publishing_connected"])
            self.assertEqual((root / "versions" / "v1" / "latest_post.json").name, "latest_post.json")


if __name__ == "__main__":
    unittest.main()
