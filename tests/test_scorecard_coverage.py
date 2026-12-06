import unittest
from datetime import datetime, timezone

from intelligence.company_intelligence_scorecard import (
    build_company_scorecard,
    calculate_strategic_score,
)


class ScorecardCoverageTests(unittest.TestCase):
    def test_missing_financial_data_is_not_scored_as_zero(self):
        result = build_company_scorecard(
            {"symbol": "ABB", "company_name": "ABB India"},
            [],
            None,
            [],
            None,
        )

        self.assertEqual(result["status"], "insufficient_data")
        self.assertIsNone(result["overall_score"])
        self.assertEqual(result["available_components"], 0)

    def test_available_strategic_component_is_shown_without_inventing_overall_score(self):
        result = build_company_scorecard(
            {"symbol": "ABB", "company_name": "ABB India"},
            [],
            None,
            [{
                "current_period": "2024-25",
                "created_at": datetime(2025, 1, 1, tzinfo=timezone.utc),
                "findings": [{
                    "category": "business_expansion",
                    "current_evidence": [{
                        "evidence_strength": "high",
                    }],
                }],
            }],
            None,
        )

        self.assertEqual(result["status"], "partial_data")
        self.assertIsNone(result["overall_score"])
        self.assertEqual(result["available_components"], 1)
        self.assertEqual(
            result["components"]["strategic_signals"]["score"],
            85,
        )

    def test_mixed_naive_and_aware_timestamps_are_orderable(self):
        reports = [
            {
                "current_period": "2024-25",
                "created_at": datetime(2025, 1, 1),
                "findings": [{
                    "category": "business_expansion",
                    "current_evidence": [{
                        "evidence_strength": "moderate",
                    }],
                }],
            },
            {
                "current_period": "2024-25",
                "created_at": datetime(2025, 2, 1, tzinfo=timezone.utc),
                "findings": [{
                    "category": "business_expansion",
                    "current_evidence": [{
                        "evidence_strength": "high",
                    }],
                }],
            },
        ]

        score, details = calculate_strategic_score(reports)

        self.assertEqual(details["status"], "available")
        self.assertEqual(score, 85)


if __name__ == "__main__":
    unittest.main()
