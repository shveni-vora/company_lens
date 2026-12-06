import unittest
from unittest.mock import patch

from frontend.data_service import get_scorecard_report
from intelligence.company_intelligence_scorecard import ANALYSIS_VERSION


class ScorecardReportLookupTests(unittest.TestCase):
    @patch("frontend.data_service.get_project_symbols", return_value=["ABB", "AMBUJACEM"])
    @patch(
        "frontend.data_service.get_latest_report",
        return_value={"scorecards": [{"company_symbol": "ABB"}, {"company_symbol": "AMBUJACEM"}]},
    )
    def test_dashboard_uses_the_scorecard_producer_version(self, get_report, get_symbols):
        database = object()

        result = get_scorecard_report(database)

        self.assertEqual(len(result["scorecards"]), 2)
        self.assertEqual(get_report.call_args.args[:2], (database, "company_intelligence_scorecard"))
        self.assertEqual(get_report.call_args.kwargs["analysis_version"], ANALYSIS_VERSION)
        self.assertEqual(get_report.call_args.kwargs["required_status"], "completed")
        get_symbols.assert_called_once_with(database)


if __name__ == "__main__":
    unittest.main()
