import unittest

from intelligence.strategic_change_tracker import build_report


class StrategicTrackerCohortTests(unittest.TestCase):
    def test_tracker_runs_for_only_the_requested_company(self):
        from unittest.mock import patch

        from pipeline.nifty100_batch_pipeline import run_company_strategic_analysis

        expected = {
            "company_results": [{
                "company_symbol": "ABB",
                "status": "completed",
            }],
            "companies_completed": 1,
        }
        with patch(
            "intelligence.strategic_change_tracker.run_strategic_change_tracker",
            return_value=expected,
        ) as tracker:
            status = run_company_strategic_analysis("ABB")

        tracker.assert_called_once_with(
            company_symbol="ABB",
            persist=True,
        )
        self.assertEqual(status, "completed")

    def test_comparison_report_uses_source_company_symbol(self):
        previous = {
            "company_symbol": "ABB",
            "financial_year": "2023-24",
        }
        current = {
            "company_symbol": "ABB",
            "financial_year": "2024-25",
        }

        report = build_report(
            previous,
            current,
            {},
            {},
            {},
            {},
        )

        self.assertEqual(report["company_symbol"], "ABB")
        self.assertEqual(report["report_status"], "completed")
        self.assertEqual(report["scope"], "company_lens_57_company_cohort")
        self.assertEqual(report["summary"]["total_categories"], 7)


if __name__ == "__main__":
    unittest.main()
