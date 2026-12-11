import unittest
from human_review import (
    REVIEW_DECISIONS, REVIEW_ITEMS, SCORE_CRITERIA, ROLE_CHECKS,
    build_human_review_checklist, evaluate_review_score, validate_review_submission,
)


class HumanReviewChecklistTests(unittest.TestCase):
    def test_checklist_starts_pending_and_requires_approval(self):
        checklist=build_human_review_checklist()
        self.assertEqual(checklist["status"],"pending")
        self.assertEqual(checklist["decision"],"pending")
        self.assertTrue(checklist["approval_required_before_publishing"])
        self.assertEqual(len(checklist["items"]),len(REVIEW_ITEMS))
        self.assertEqual(set(checklist["score"]["criteria"]),set(SCORE_CRITERIA))

    def test_required_review_areas_are_present(self):
        ids={item["id"] for item in REVIEW_ITEMS}
        self.assertTrue({"visual_relevance","mobile_legibility","audio_clarity","audience_sensitivity","factual_accuracy","practical_value"}.issubset(ids))

    def test_checklist_instances_are_independent(self):
        first=build_human_review_checklist(); second=build_human_review_checklist()
        first["items"][0]["status"]="approved"
        self.assertEqual(second["items"][0]["status"],"pending")

    def test_decision_states_are_explicit(self):
        self.assertEqual(REVIEW_DECISIONS,("pending","approved","needs_revision","rejected"))

    def valid_submission(self):
        return {
            "scores":{key:4 for key in SCORE_CRITERIA},
            "role_checks":{role:{item:True for item in checks} for role,checks in ROLE_CHECKS.items()},
            "hard_rules_passed":True,"ai_disclosure_confirmed":True,
        }

    def test_24_of_30_with_no_low_score_passes_review_gate(self):
        data=self.valid_submission()
        data["scores"]={key:4 for key in SCORE_CRITERIA}
        self.assertEqual(validate_review_submission(data)["decision"],"approved")

    def test_score_below_24_fails(self):
        data=self.valid_submission()
        data["scores"]={key:3 for key in SCORE_CRITERIA}
        self.assertEqual(validate_review_submission(data)["decision"],"needs_revision")

    def test_any_score_below_3_fails_even_if_total_is_high(self):
        data=self.valid_submission()
        data["scores"]={key:5 for key in SCORE_CRITERIA}
        data["scores"]["visuals"]=2
        self.assertEqual(validate_review_submission(data)["decision"],"needs_revision")

    def test_missing_role_check_fails(self):
        data=self.valid_submission()
        data["role_checks"]["media"]["anatomy"]=False
        result=validate_review_submission(data)
        self.assertEqual(result["decision"],"needs_revision")
        self.assertIn("media.anatomy",result["failed_role_checks"])

    def test_hard_rule_and_disclosure_are_mandatory(self):
        data=self.valid_submission(); data["hard_rules_passed"]=False
        self.assertEqual(validate_review_submission(data)["decision"],"needs_revision")
        data=self.valid_submission(); data["ai_disclosure_confirmed"]=False
        self.assertEqual(validate_review_submission(data)["decision"],"needs_revision")

    def test_explicit_rejection_requires_reason(self):
        data=self.valid_submission(); data["decision"]="rejected"
        with self.assertRaisesRegex(ValueError,"rejection reason"):
            validate_review_submission(data)
        data["rejection_reason"]="Fails the truth check."
        self.assertEqual(validate_review_submission(data)["decision"],"rejected")

    def test_score_range_is_validated(self):
        with self.assertRaisesRegex(ValueError,"integer from 1 to 5"):
            evaluate_review_score({**{key:4 for key in SCORE_CRITERIA},"hook":6})


if __name__=="__main__":
    unittest.main()
