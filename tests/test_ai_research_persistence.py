import unittest

from intelligence.ai_research_engine import persist_research_record_safely


class FailingResearchCollection:
    def insert_one(self, record):
        raise RuntimeError("Atlas quota exceeded")


class FakeDatabase:
    def __getitem__(self, name):
        if name == "research_queries":
            return FailingResearchCollection()
        raise KeyError(name)


class ResearchPersistenceSafetyTests(unittest.TestCase):
    def test_generated_record_persistence_failure_is_returned_not_raised(self):
        record = {
            "question": "What changed?",
            "answer": "A grounded answer.",
            "evidence": [{"source_url": "https://example.test/source.pdf"}],
        }

        record_id, error = persist_research_record_safely(FakeDatabase(), record)

        self.assertIsNone(record_id)
        self.assertIn("Atlas quota exceeded", error)
        self.assertEqual(record["answer"], "A grounded answer.")
        self.assertEqual(len(record["evidence"]), 1)


if __name__ == "__main__":
    unittest.main()
