import unittest

from pipeline.nifty100_batch_pipeline import classify_company_download_status


class CompanyDownloadStatusTests(unittest.TestCase):
    def test_zero_target_documents_is_not_completed(self):
        self.assertEqual(
            classify_company_download_status({
                "target_documents": 0,
                "downloaded": 0,
                "skipped": 0,
                "failed": 0,
            }),
            "no_target_documents",
        )

    def test_verified_downloads_and_verified_skips_complete_stage(self):
        self.assertEqual(
            classify_company_download_status({
                "target_documents": 4,
                "downloaded": 2,
                "skipped": 2,
                "failed": 0,
            }),
            "completed",
        )

    def test_mixed_success_and_failure_is_partial(self):
        self.assertEqual(
            classify_company_download_status({
                "target_documents": 4,
                "downloaded": 2,
                "skipped": 0,
                "failed": 2,
            }),
            "partial",
        )

    def test_missing_outcome_for_a_target_prevents_completed_status(self):
        self.assertEqual(
            classify_company_download_status({
                "target_documents": 3,
                "downloaded": 2,
                "skipped": 0,
                "failed": 0,
            }),
            "partial",
        )

    def test_all_failed_is_failed(self):
        self.assertEqual(
            classify_company_download_status({
                "target_documents": 3,
                "downloaded": 0,
                "skipped": 0,
                "failed": 3,
            }),
            "failed",
        )

    def test_extraction_with_no_downloaded_documents_is_not_completed(self):
        from pipeline.nifty100_batch_pipeline import classify_company_extraction_status

        self.assertEqual(
            classify_company_extraction_status({
                "downloaded_filings": 0,
                "extracted_filings": 0,
                "failed_extractions": 0,
            }),
            "no_downloaded_documents",
        )

    def test_extraction_requires_all_downloaded_filings_to_have_pages(self):
        from pipeline.nifty100_batch_pipeline import classify_company_extraction_status

        self.assertEqual(
            classify_company_extraction_status({
                "downloaded_filings": 4,
                "extracted_filings": 2,
                "failed_extractions": 0,
            }),
            "partial",
        )

    def test_extraction_is_completed_only_when_all_downloaded_filings_are_extracted(self):
        from pipeline.nifty100_batch_pipeline import classify_company_extraction_status

        self.assertEqual(
            classify_company_extraction_status({
                "downloaded_filings": 4,
                "extracted_filings": 4,
                "failed_extractions": 0,
            }),
            "completed",
        )

    def test_extraction_failures_prevent_completed_status(self):
        from pipeline.nifty100_batch_pipeline import classify_company_extraction_status

        self.assertEqual(
            classify_company_extraction_status({
                "downloaded_filings": 4,
                "extracted_filings": 3,
                "failed_extractions": 1,
            }),
            "partial",
        )


class CompletePageArchiveTests(unittest.TestCase):
    def test_complete_contiguous_page_archive_is_accepted(self):
        from pipeline.nifty100_batch_pipeline import is_complete_page_archive

        self.assertTrue(is_complete_page_archive([1, 2, 3], 3))

    def test_partial_duplicate_and_unknown_page_archives_are_rejected(self):
        from pipeline.nifty100_batch_pipeline import is_complete_page_archive

        self.assertFalse(is_complete_page_archive([1, 2], 3))
        self.assertFalse(is_complete_page_archive([1, 2, 2], 3))
        self.assertFalse(is_complete_page_archive([], 0))
        self.assertFalse(is_complete_page_archive([1, 2], None))


if __name__ == "__main__":
    unittest.main()
