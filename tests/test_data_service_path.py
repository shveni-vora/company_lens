import tempfile
import unittest
from pathlib import Path

from frontend.data_service import _local_file_exists, has_complete_page_archive


class LocalFileCoverageTests(unittest.TestCase):
    def test_existing_file_is_detected(self):
        with tempfile.NamedTemporaryFile() as handle:
            self.assertTrue(_local_file_exists(handle.name))

    def test_complete_page_archive_requires_every_contiguous_page(self):
        self.assertTrue(has_complete_page_archive([1, 2, 3], 3))
        self.assertFalse(has_complete_page_archive([1, 3], 3))
        self.assertFalse(has_complete_page_archive([1, 2, 2], 3))
        self.assertFalse(has_complete_page_archive([1, 2], None))

    def test_missing_or_invalid_paths_are_safe(self):
        self.assertFalse(_local_file_exists(None))
        self.assertFalse(_local_file_exists(""))
        self.assertFalse(_local_file_exists(123))
        self.assertFalse(_local_file_exists(str(Path("missing-company-lens-file.pdf"))))


if __name__ == "__main__":
    unittest.main()
