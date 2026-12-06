import unittest

from pipeline.pdf_extractor import validate_persisted_page_numbers


class PersistedPageArchiveTests(unittest.TestCase):
    def test_accepts_complete_contiguous_page_sequence(self):
        self.assertEqual(
            validate_persisted_page_numbers([1, 2, 3, 4], 4),
            4,
        )

    def test_rejects_missing_page_record(self):
        with self.assertRaises(RuntimeError):
            validate_persisted_page_numbers([1, 2, 4], 4)

    def test_rejects_duplicate_or_out_of_range_page_records(self):
        with self.assertRaises(RuntimeError):
            validate_persisted_page_numbers([1, 2, 2, 3], 3)


if __name__ == "__main__":
    unittest.main()
