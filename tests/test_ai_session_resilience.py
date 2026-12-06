import unittest
from unittest.mock import patch

from intelligence.ai_research_engine import resolve_research_company


class AIResearchSessionResilienceTests(unittest.TestCase):
    @patch("intelligence.ai_research_engine.identify_company", return_value=None)
    @patch(
        "intelligence.ai_research_engine.resolve_company_context",
        side_effect=RuntimeError("MongoDB write quota exceeded"),
    )
    def test_unavailable_session_does_not_raise_or_invent_company(
        self,
        resolve_context,
        identify_company,
    ):
        company, resolution = resolve_research_company(
            question="Summarize the latest developments",
            companies=[],
            session_id="session-123",
        )

        self.assertIsNone(company)
        self.assertFalse(resolution["resolved"])
        self.assertEqual(resolution["resolution_source"], "session_unavailable")
        self.assertIn("MongoDB write quota exceeded", resolution["session_error"])
        resolve_context.assert_called_once_with(session_id="session-123")


if __name__ == "__main__":
    unittest.main()
