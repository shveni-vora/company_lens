import unittest

from pipeline.generalized_financial_extractor import build_candidates


class FakeCursor(list):
    def batch_size(self, size):
        self.requested_batch_size = size
        return self


class FakeDocumentPages:
    def __init__(self, pages):
        self.pages = pages
        self.cursor = None

    def find(self, query, projection):
        self.cursor = FakeCursor(self.pages)
        return self.cursor


class FakeDatabase:
    def __init__(self, pages):
        self.document_pages = FakeDocumentPages(pages)


class FinancialExtractorStreamingTests(unittest.TestCase):
    def test_candidate_builder_streams_without_server_side_sort(self):
        page_text = (
            "Consolidated financial statements FY 2024-25 and FY 2023-24 "
            "(₹ in crore)\n"
            "Revenue from operations 100 90"
        )
        db = FakeDatabase([{
            "company_symbol": "INFY",
            "document_sha256": "a" * 64,
            "document_url": "https://example.test/annual-report.pdf",
            "page_number": 12,
            "has_text": True,
            "page_text": page_text,
        }])

        candidates, outcomes = build_candidates(db, ["INFY"])

        self.assertEqual(db.document_pages.cursor.requested_batch_size, 500)
        self.assertEqual(len(candidates), 2)
        self.assertEqual(
            {item["period_label"] for item in candidates},
            {"2024-25", "2023-24"},
        )
        self.assertEqual(outcomes["candidate_rows_found"], 1)


if __name__ == "__main__":
    unittest.main()
