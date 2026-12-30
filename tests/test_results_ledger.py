import json
import tempfile
import unittest
from pathlib import Path

from results_ledger import (
    append_result,
    build_result_entry,
    load_results,
    summarize_learning,
)


class ResultsLedgerTests(unittest.TestCase):
    def test_entry_is_operator_entered_and_never_publishing_connected(self):
        entry = build_result_entry(
            topic="one-small-choice", status="manual_publish_confirmed",
            campaign_day=1, pillar="recognition", platforms=["instagram", "tiktok"],
            published_on="2027-01-01", metrics={"views": 120, "saves": 9},
            notes="Manually checked on a phone.",
        )
        self.assertEqual(entry["metrics_source"], "operator_entered")
        self.assertFalse(entry["analytics_api_connected"])
        self.assertFalse(entry["publishing_connected"])
        self.assertTrue(entry["rehearsal_day"])

    def test_invalid_metrics_and_unknown_platforms_rejected(self):
        with self.assertRaisesRegex(ValueError, "whole number"):
            build_result_entry(topic="t", status="manual_publish_confirmed", published_on="2027-01-01", platforms=["instagram"], metrics={"views": -1})
        with self.assertRaisesRegex(ValueError, "Unsupported result platform"):
            build_result_entry(topic="t", status="manual_publish_confirmed", published_on="2027-01-01", platforms=["myspace"])
        with self.assertRaisesRegex(ValueError, "Unknown campaign pillar"):
            build_result_entry(topic="t", status="manual_publish_confirmed", published_on="2027-01-01", platforms=["instagram"], pillar="unknown")

    def test_ledger_summary_needs_human_data_before_learning(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results_ledger.jsonl"
            empty = summarize_learning(path)
            self.assertEqual(empty["confidence"], "insufficient_data")
            self.assertFalse(empty["pillar_shares_changed"])
            for day in range(1, 5):
                append_result(path, build_result_entry(
                    topic=f"day-{day}", status="manual_publish_confirmed",
                    campaign_day=day, pillar="recognition", platforms=["instagram"],
                    published_on=f"2027-01-0{day}", metrics={"views": 100 + day * 10},
                ))
            append_result(path, build_result_entry(
                topic="day-5", status="manual_publish_confirmed",
                campaign_day=5, pillar="recognition", platforms=["instagram"],
                published_on="2027-01-05", metrics={"likes": 20},
            ))
            summary = summarize_learning(path)
            self.assertEqual(summary["rows"], 5)
            self.assertEqual(summary["manual_publish_confirmed"], 5)
            self.assertEqual(summary["operator_metric_rows"], 5)
            self.assertEqual(summary["confidence"], "advisory")
            self.assertEqual(summary["by_pillar"]["recognition"]["publishes"], 5)
            self.assertEqual(summary["by_pillar"]["recognition"]["average_per_observed_entry"]["views"], 125.0)
            self.assertEqual(summary["by_pillar"]["recognition"]["average_per_observed_entry"]["likes"], 20.0)
            self.assertEqual(summary["by_platform"]["instagram"]["publishes"], 5)
            self.assertFalse(summary["analytics_api_connected"])
            self.assertEqual(len(load_results(path)), 5)

    def test_confirmed_publish_requires_date_and_platform(self):
        with self.assertRaisesRegex(ValueError, "published_on is required"):
            build_result_entry(topic="t", status="manual_publish_confirmed")
        with self.assertRaisesRegex(ValueError, "At least one platform"):
            build_result_entry(topic="t", status="manual_publish_confirmed",
                               published_on="2027-01-01")
        with self.assertRaisesRegex(ValueError, "only valid for a confirmed"):
            build_result_entry(topic="t", status="not_published", metrics={"views": 10})

    def test_metrics_must_be_non_negative_whole_numbers(self):
        with self.assertRaisesRegex(ValueError, "whole number"):
            build_result_entry(topic="t", status="manual_publish_confirmed",
                               published_on="2027-01-01", platforms=["instagram"],
                               metrics={"views": 1.5})
        with self.assertRaisesRegex(ValueError, "whole number"):
            build_result_entry(topic="t", status="manual_publish_confirmed",
                               published_on="2027-01-01", platforms=["instagram"],
                               metrics={"views": True})

    def test_rejects_noncanonical_iso_date(self):
        with self.assertRaisesRegex(ValueError, "valid calendar date"):
            build_result_entry(topic="t", status="manual_publish_confirmed",
                               published_on="2027-1-1", platforms=["instagram"])

    def test_not_published_rows_do_not_count_as_results(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "results_ledger.jsonl"
            append_result(path, build_result_entry(topic="draft", status="not_published"))
            summary = summarize_learning(path)
            self.assertEqual(summary["rows"], 1)
            self.assertEqual(summary["manual_publish_confirmed"], 0)
            self.assertEqual(summary["confidence"], "insufficient_data")


if __name__ == "__main__":
    unittest.main()
