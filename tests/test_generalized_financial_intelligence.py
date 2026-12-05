import unittest

from intelligence.generalized_financial_intelligence import (
    margin,
    percent_change,
    resolve_metric_period,
)
from pipeline.generalized_financial_extractor import (
    detect_consolidation,
    extract_periods,
    parse_candidate_page,
)
from database.project_scope import PROJECT_COMPANY_LIMIT, PROJECT_COMPANY_SYMBOLS
from database.sector_classification import classify_industry_sector, industry_sector_label


class ProjectScopeTests(unittest.TestCase):
    def test_project_cohort_is_exactly_57_unique_symbols(self):
        self.assertEqual(PROJECT_COMPANY_LIMIT, 57)
        self.assertEqual(len(PROJECT_COMPANY_SYMBOLS), 57)
        self.assertEqual(len(set(PROJECT_COMPANY_SYMBOLS)), 57)
        self.assertEqual(PROJECT_COMPANY_SYMBOLS[-1], "KOTAKBANK")


class SectorClassificationTests(unittest.TestCase):
    def test_all_industry_labels_in_frozen_cohort_are_classifiable(self):
        industries = [
            "Capital Goods", "Power", "Metals & Mining", "Services",
            "Construction Materials", "Healthcare", "Consumer Durables",
            "Financial Services", "Automobile and Auto Components",
            "Telecommunication", "Oil Gas & Consumable Fuels",
            "Fast Moving Consumer Goods", "Realty", "Consumer Services",
            "Information Technology",
        ]
        for industry in industries:
            with self.subTest(industry=industry):
                self.assertIsNotNone(classify_industry_sector(industry))

    def test_expected_broad_sector_mappings(self):
        expected = {
            "Capital Goods": "Industrials",
            "Power": "Energy & Utilities",
            "Metals & Mining": "Materials",
            "Services": "Industrials",
            "Construction Materials": "Materials",
            "Healthcare": "Healthcare",
            "Consumer Durables": "Consumer Discretionary",
            "Financial Services": "Financials",
            "Automobile and Auto Components": "Automobiles",
            "Telecommunication": "Communication Services",
            "Oil Gas & Consumable Fuels": "Energy & Utilities",
            "Fast Moving Consumer Goods": "Consumer Staples",
            "Realty": "Real Estate",
            "Consumer Services": "Consumer Discretionary",
            "Information Technology": "Information Technology",
        }
        for industry, sector in expected.items():
            with self.subTest(industry=industry):
                self.assertEqual(classify_industry_sector(industry), sector)

    def test_explicit_sector_is_preserved(self):
        self.assertEqual(industry_sector_label("Capital Goods", "Custom Sector"), "Custom Sector")

    def test_unmapped_industry_is_not_guessed(self):
        self.assertIsNone(classify_industry_sector("Unmapped Industry"))
        self.assertEqual(industry_sector_label("Unmapped Industry", "Unknown"), "Sector not classified")


class GeneralizedFinancialExtractorTests(unittest.TestCase):
    def setUp(self):
        self.page = {
            "company_symbol": "TESTCO",
            "document_sha256": "a" * 64,
            "document_url": "https://example.test/annual-report.pdf",
            "page_number": 12,
            "page_text": (
                "Consolidated Statement of Profit and Loss\n"
                "Amounts in INR crore\n"
                "For the year ended 31 March 2025 and 31 March 2024\n"
                "Revenue from operations 1,23,456.00 1,11,111.00\n"
                "Profit after tax 10,000 9,000\n"
            ),
        }

    def test_periods_are_explicit_and_ordered(self):
        self.assertEqual(
            extract_periods(self.page["page_text"]),
            ["2024-25", "2023-24"],
        )

    def test_consolidation_is_not_guessed(self):
        self.assertEqual(detect_consolidation(self.page["page_text"]), "consolidated")
        self.assertIsNone(detect_consolidation("Statement of Profit and Loss"))

    def test_parser_emits_pending_candidates_with_source_metadata(self):
        candidates, status = parse_candidate_page(self.page)
        self.assertEqual(status, "candidate_rows_found")
        self.assertEqual(len(candidates), 4)
        revenue = [
            item for item in candidates
            if item["metric"] == "revenue_from_operations"
        ]
        self.assertEqual(
            [item["metric_value"] for item in revenue],
            [123456, 111111],
        )
        self.assertTrue(all(item["validation_status"] == "pending" for item in candidates))
        self.assertTrue(all(item["document_sha256"] == "a" * 64 for item in candidates))
        self.assertTrue(all(item["page_number_convention"] == "1-based PDF page number" for item in candidates))

    def test_ambiguous_periods_are_skipped(self):
        page = dict(self.page)
        page["page_text"] = "Consolidated statement, INR crore, Revenue from operations 100 90"
        candidates, status = parse_candidate_page(page)
        self.assertEqual(candidates, [])
        self.assertEqual(status, "two_explicit_comparison_periods_not_found")


class GeneralizedFinancialAnalysisTests(unittest.TestCase):
    def test_percentage_change_handles_zero_base(self):
        self.assertIsNone(percent_change(10, 0))
        self.assertEqual(percent_change(110, 100), 10.0)
        self.assertEqual(percent_change(90, 100), -10.0)

    def test_margin_handles_zero_denominator(self):
        self.assertIsNone(margin(10, 0))
        self.assertEqual(margin(10, 100), 10.0)

    def test_duplicate_resolution_rejects_conflicting_values(self):
        records = [
            {"metric_value": 100, "unit": "INR crore"},
            {"metric_value": 105, "unit": "INR crore"},
        ]
        selected, status = resolve_metric_period(records)
        self.assertIsNone(selected)
        self.assertEqual(status, "conflicting_duplicate_values")

    def test_duplicate_resolution_accepts_agreeing_values(self):
        records = [
            {"metric_value": 100, "unit": "INR crore"},
            {"metric_value": 100, "unit": "INR crore"},
        ]
        selected, status = resolve_metric_period(records)
        self.assertIsNotNone(selected)
        self.assertEqual(status, "duplicate_sources_agree")


if __name__ == "__main__":
    unittest.main()
