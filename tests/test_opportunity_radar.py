import unittest

from intelligence.cross_company_opportunity_radar import (
    build_radar_opportunities,
    deduplicate_evidence,
    extract_report_evidence,
)


def evidence(company, category, page, excerpt):
    return {
        "company_symbol": company,
        "category": category,
        "period": "2024-25",
        "document_url": f"https://example.test/{company}.pdf",
        "document_sha256": (company.lower() * 64)[:64],
        "pdf_page_number": page,
        "source_excerpt": excerpt,
    }


class OpportunityRadarAggregationTests(unittest.TestCase):
    def test_multiple_themes_are_all_aggregated(self):
        items = [
            evidence("ABB", "business_expansion", 10, "Expansion plan"),
            evidence("BEL", "business_expansion", 12, "New facility"),
            evidence("CIPLA", "technology_innovation", 18, "Digital platform"),
            evidence("DLF", "technology_innovation", 21, "Automation program"),
        ]

        opportunities = build_radar_opportunities(items)

        self.assertEqual(
            {item["category"] for item in opportunities},
            {"business_expansion", "technology_innovation"},
        )
        self.assertEqual(len(opportunities), 2)
        self.assertTrue(
            all(item["coverage_status"] == "multi_company_candidate"
                for item in opportunities)
        )

    def test_single_company_theme_remains_visible_but_unqualified(self):
        opportunities = build_radar_opportunities([
            evidence("ABB", "sustainability", 10, "Renewable energy"),
        ])

        self.assertEqual(len(opportunities), 1)
        self.assertEqual(
            opportunities[0]["coverage_status"],
            "insufficient_company_coverage",
        )
        self.assertIsNone(opportunities[0]["priority_score"])

    def test_extraction_rejects_untraceable_or_mismatched_source_evidence(self):
        report = {
            "company_symbol": "ABB",
            "analysis_version": "1.3.0",
            "previous_period": "2023-24",
            "current_period": "2024-25",
            "findings": [{
                "category": "business_expansion",
                "previous_evidence": [],
                "current_evidence": [
                    {
                        "company_symbol": "ABB",
                        "document_url": "https://example.test/abb.pdf",
                        "document_sha256": "a" * 64,
                        "pdf_page_number": 10,
                        "source_excerpts": ["A traceable expansion passage."],
                    },
                    {
                        "company_symbol": "BEL",
                        "document_url": "https://example.test/bel.pdf",
                        "document_sha256": "b" * 64,
                        "pdf_page_number": 11,
                        "source_excerpts": ["Mismatched company identity."],
                    },
                    {
                        "company_symbol": "ABB",
                        "document_url": "https://example.test/abb-no-page.pdf",
                        "document_sha256": "c" * 64,
                        "source_excerpts": ["Missing page reference."],
                    },
                    {
                        "company_symbol": "ABB",
                        "document_url": "https://example.test/abb-no-excerpt.pdf",
                        "document_sha256": "d" * 64,
                        "pdf_page_number": 12,
                        "source_excerpts": [],
                    },
                ],
            }],
        }

        extracted = extract_report_evidence(report)

        self.assertEqual(len(extracted), 1)
        self.assertEqual(extracted[0]["company_symbol"], "ABB")
        self.assertEqual(
            extracted[0]["source_excerpt"],
            "A traceable expansion passage.",
        )

    def test_evidence_deduplication_uses_company_theme_document_page_excerpt(self):
        item = evidence("ABB", "business_expansion", 10, "Expansion plan")
        duplicate = dict(item)
        unique = evidence("BEL", "business_expansion", 10, "Expansion plan")

        result = deduplicate_evidence([item, duplicate, unique])

        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
