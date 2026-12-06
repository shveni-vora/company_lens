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


if __name__ == "__main__":
    unittest.main()
