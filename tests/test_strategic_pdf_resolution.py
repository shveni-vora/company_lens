import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from intelligence.strategic_change_tracker import resolve_pdf_path


class StrategicPDFResolutionTests(unittest.TestCase):
    def test_missing_machine_local_path_downloads_and_verifies_nse_source(self):
        payload = b"%PDF-1.4\nCompany Lens strategic report fixture\n"
        expected_hash = hashlib.sha256(payload).hexdigest()

        with tempfile.TemporaryDirectory() as temp_dir:
            response = Mock()
            response.iter_content.return_value = [payload]
            response.raise_for_status.return_value = None

            with patch(
                "intelligence.strategic_change_tracker.tempfile.gettempdir",
                return_value=temp_dir,
            ), patch(
                "intelligence.strategic_change_tracker.requests.get",
                return_value=response,
            ) as get:
                path = resolve_pdf_path({
                    "financial_year": "2024-25",
                    "local_path": "missing-machine-specific/path/report.pdf",
                    "document_url": "https://nsearchives.nseindia.com/reports/report.pdf",
                    "sha256": expected_hash,
                })

            self.assertTrue(path.is_file())
            self.assertEqual(path.read_bytes(), payload)
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), expected_hash)
            get.assert_called_once()
            self.assertTrue(get.call_args.kwargs["stream"])
            self.assertEqual(get.call_args.kwargs["timeout"], (15, 90))

    def test_non_nse_or_non_https_fallback_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            with patch(
                "intelligence.strategic_change_tracker.tempfile.gettempdir",
                return_value=temp_dir,
            ):
                with self.assertRaisesRegex(ValueError, "approved HTTPS NSE source URL"):
                    resolve_pdf_path({
                        "financial_year": "2024-25",
                        "local_path": "missing/report.pdf",
                        "document_url": "http://example.com/report.pdf",
                        "sha256": "a" * 64,
                    })


if __name__ == "__main__":
    unittest.main()
