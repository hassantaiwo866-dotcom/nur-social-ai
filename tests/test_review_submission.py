import json
import tempfile
import unittest
from pathlib import Path
from human_review import SCORE_CRITERIA, ROLE_CHECKS
from review_submission import apply_review


class ReviewSubmissionTests(unittest.TestCase):
    def submission(self):
        return {
            "decision":"approved",
            "scores":{key:4 for key in SCORE_CRITERIA},
            "role_checks":{role:{item:True for item in checks} for role,checks in ROLE_CHECKS.items()},
            "hard_rules_passed":True,
            "ai_disclosure_confirmed":True,
            "reviewer_notes":"Reviewed on phone.",
        }

    def test_approval_is_persisted_without_publishing(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/"latest_post.json"
            submission=Path(folder)/"review.json"
            package.write_text(json.dumps({"topic":"test"}),encoding="utf-8")
            submission.write_text(json.dumps(self.submission()),encoding="utf-8")
            result=apply_review(package,submission)
            saved=json.loads(package.read_text(encoding="utf-8"))
            self.assertEqual(result["decision"],"approved")
            self.assertEqual(saved["human_review"]["score"]["total"],24)
            self.assertEqual(saved["publication_status"],"not_published")

    def test_failed_review_is_persisted_and_returns_needs_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            package=Path(folder)/"latest_post.json"
            submission=Path(folder)/"review.json"
            package.write_text(json.dumps({"topic":"test"}),encoding="utf-8")
            data=self.submission()
            data["scores"]["visuals"]=2
            submission.write_text(json.dumps(data),encoding="utf-8")
            result=apply_review(package,submission)
            saved=json.loads(package.read_text(encoding="utf-8"))
            self.assertEqual(result["decision"],"needs_revision")
            self.assertEqual(saved["human_review"]["decision"],"needs_revision")
            self.assertEqual(saved["publication_status"],"not_published")


if __name__=="__main__":
    unittest.main()
