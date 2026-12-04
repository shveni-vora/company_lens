
"""
Company Lens - Session Follow-up Memory Test
Tests persistent company context and research history.
"""

from database.mongodb import connect_to_mongodb

from intelligence.session_followup_memory import (
    create_session,
    add_user_question,
    add_research_response,
    resolve_company_context,
    get_session_context,
)


def main():

    print("\nCOMPANY LENS - SESSION MEMORY TEST")
    print("=" * 60)

    # --------------------------------------------------------
    # 1. Fetch the latest completed research record
    # --------------------------------------------------------

    client, db = connect_to_mongodb()

    try:
        research_record = db["research_queries"].find_one(
            {"company_symbol": "RELIANCE"},
            sort=[("created_at", -1)]
        )
    finally:
        client.close()

    if not research_record:
        raise RuntimeError(
            "No Reliance research record found in MongoDB."
        )

    print("\nSTEP 1: Latest research record retrieved")
    print("Company:", research_record.get("company_symbol"))
    print("Research version:", research_record.get("research_version"))
    print("Research record ID:", research_record["_id"])

    # --------------------------------------------------------
    # 2. Create a new session
    # --------------------------------------------------------

    session_id = create_session(
        session_title="Reliance Financial Research Test"
    )

    print("\nSTEP 2: Research session created")
    print("Session ID:", session_id)

    # --------------------------------------------------------
    # 3. Store the original question with explicit company
    # --------------------------------------------------------

    original_question = (
        research_record.get("question")
        or "What is Reliance's revenue and profit after tax?"
    )

    add_user_question(
        session_id=session_id,
        question=original_question,
        company_symbol="RELIANCE",
        company_name=research_record.get(
            "company_name",
            "Reliance Industries Limited"
        ),
        topics=["revenue", "profit_after_tax", "financial_anomalies"],
    )

    print("\nSTEP 3: Original question stored")
    print("Question:", original_question)
    print("Company context: RELIANCE")

    # --------------------------------------------------------
    # 4. Store the completed research reference
    # --------------------------------------------------------

    add_research_response(
        session_id=session_id,
        research_record=research_record,
    )

    print("\nSTEP 4: Research response reference stored")
    print("Research record linked:", research_record["_id"])

    # --------------------------------------------------------
    # 5. Store a follow-up without naming the company
    # --------------------------------------------------------

    follow_up_question = "What about its other income?"

    add_user_question(
        session_id=session_id,
        question=follow_up_question,
        topics=["other_income"],
    )

    print("\nSTEP 5: Follow-up question stored")
    print("Question:", follow_up_question)
    print("Company explicitly supplied: No")

    # --------------------------------------------------------
    # 6. Resolve the company from session memory
    # --------------------------------------------------------

    resolution = resolve_company_context(
        session_id=session_id
    )

    print("\nSTEP 6: Company context resolution")
    print("Resolved:", resolution["resolved"])
    print("Company:", resolution["company_symbol"])
    print("Resolution source:", resolution["resolution_source"])

    # --------------------------------------------------------
    # 7. Retrieve the complete session context
    # --------------------------------------------------------

    context = get_session_context(
        session_id=session_id,
        turn_limit=10,
    )

    print("\nSTEP 7: Retrieved session context")
    print("Session ID:", context["session_id"])
    print("Company:", context["company_symbol"])
    print("Total turns:", context["total_turn_count"])
    print("Topics:", context["topics"])
    print("Research references:", context["research_record_ids"])

    print("\nPrevious questions:")

    for index, question in enumerate(
        context["previous_questions"],
        start=1
    ):
        print(f"{index}. {question}")

    print("\nPrevious research records:")

    for research in context["previous_research"]:
        print(
            "- Record:",
            research["research_record_id"],
            "| Evidence count:",
            research["evidence_count"],
        )

    # --------------------------------------------------------
    # 8. Assertions
    # --------------------------------------------------------

    assert resolution["resolved"] is True
    assert resolution["company_symbol"] == "RELIANCE"
    assert resolution["resolution_source"] == "session_memory"

    assert context["company_symbol"] == "RELIANCE"
    assert context["total_turn_count"] == 3

    assert len(context["previous_questions"]) == 2
    assert len(context["previous_research"]) == 1

    assert "other_income" in context["topics"]
    assert str(research_record["_id"]) in (
        context["research_record_ids"]
    )

    print("\n" + "=" * 60)
    print("ALL SESSION MEMORY TESTS PASSED")
    print("=" * 60)

    print("\nSession ID for future integration:")
    print(session_id)

    print("\nThe session remains ACTIVE in MongoDB.")
    print("It has not been deleted or closed.")


if __name__ == "__main__":
    main()
