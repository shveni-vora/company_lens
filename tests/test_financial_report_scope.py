import unittest

from database.project_scope import PROJECT_SCOPE_ID
from intelligence.generalized_financial_intelligence import persist_analysis


class FakeReports:
    def __init__(self):
        self.call = None

    def replace_one(self, key, report, upsert=False):
        self.call = (key, report, upsert)
        return "persisted"


class FakeDatabase:
    def __init__(self):
        self.intelligence_reports = FakeReports()


class FinancialReportScopeTests(unittest.TestCase):
    def test_persisted_performance_report_contains_project_scope(self):
        db = FakeDatabase()
        report = {
            "company_symbol": "ABB",
            "report_status": "generated",
            "consolidation": "consolidated",
            "current_period": "2024-25",
            "comparison_period": "2023-24",
        }

        persist_analysis(db, report)

        key, stored_report, upsert = db.intelligence_reports.call
        self.assertEqual(key["scope"], PROJECT_SCOPE_ID)
        self.assertEqual(stored_report["scope"], PROJECT_SCOPE_ID)
        self.assertTrue(upsert)
        self.assertNotIn("scope", report)


if __name__ == "__main__":
    unittest.main()
