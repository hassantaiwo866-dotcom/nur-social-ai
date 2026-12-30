import copy
import json
import tempfile
import unittest
from pathlib import Path

from campaign_plan import (
    REHEARSAL_DAYS,
    export_day_brief,
    import_campaign_plan,
    make_template,
    pillar_allocation_target,
    validate_campaign_plan,
)


class CampaignPlanTests(unittest.TestCase):
    def test_template_matches_rulebook_pillar_shares(self):
        plan = make_template()
        self.assertEqual(plan["validation"]["status"], "valid")
        self.assertEqual(len(plan["days"]), 30)
        self.assertEqual(plan["validation"]["pillar_counts"], pillar_allocation_target())
        self.assertEqual([day["day"] for day in plan["days"]], list(range(1, 31)))
        for day in REHEARSAL_DAYS:
            self.assertTrue(plan["days"][day - 1]["rehearsal"])
            self.assertTrue(plan["days"][day - 1]["rehearsal_focus"])
        self.assertFalse(plan["validation"]["publishing_connected"])

    def test_import_from_json_file_and_export_day_brief(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.json"
            path.write_text(json.dumps(make_template()), encoding="utf-8")
            imported = import_campaign_plan(path)
            brief = export_day_brief(imported, 4)
        self.assertEqual(brief["day"], 4)
        self.assertTrue(brief["rehearsal"])
        self.assertTrue(brief["human_review_required"])
        self.assertFalse(brief["publishing_connected"])

    def test_rejects_wrong_day_count_or_duplicates(self):
        plan = make_template()
        broken = copy.deepcopy(plan)
        broken["days"] = broken["days"][:29]
        with self.assertRaisesRegex(ValueError, "exactly 30 days"):
            validate_campaign_plan(broken)
        broken = copy.deepcopy(plan)
        broken["days"][5]["day"] = 4
        with self.assertRaisesRegex(ValueError, "Duplicate campaign day"):
            validate_campaign_plan(broken)

    def test_rejects_pillar_share_drift(self):
        plan = make_template()
        plan["days"][0]["pillar"] = plan["days"][-1]["pillar"]
        with self.assertRaisesRegex(ValueError, "pillar shares"):
            validate_campaign_plan(plan)

    def test_rejects_shaming_or_unverified_product_copy(self):
        plan = make_template()
        plan["days"][0]["brief"] = "You are broken and Nūr blocks every distraction for you."
        with self.assertRaisesRegex(ValueError, "Media rulebook rejected"):
            validate_campaign_plan(plan)

    def test_warns_on_platforms_outside_initial_assumptions(self):
        plan = make_template()
        plan["days"][0]["platforms"] = ["reddit", "youtube_shorts"]
        validated = validate_campaign_plan(plan)
        warnings = " ".join(validated["validation"]["warnings"])
        self.assertIn("reddit is outside", warnings)
        self.assertIn("youtube_shorts is outside", warnings)


if __name__ == "__main__":
    unittest.main()
