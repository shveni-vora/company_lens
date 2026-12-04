
from pprint import pprint

from intelligence.session_followup_memory import get_session_context


SESSION_ID = "9953c03a-698d-41cb-a84f-2f97203eb951"


def main():
    print("\nCOMPANY LENS — SESSION HISTORY INSPECTION")
    print("=" * 55)

    context = get_session_context(
        session_id=SESSION_ID,
        turn_limit=10
    )

    if not context:
        print("ERROR: No session context returned.")
        return

    print(f"\nSession ID: {context.get('session_id')}")
    print(f"Total turns: {context.get('total_turn_count')}")
    print(f"Company: {context.get('company_symbol')}")
    
    print("\nTOPICS")
    pprint(context.get("topics", []))

    print("\nPREVIOUS QUESTIONS")
    questions = context.get("previous_questions", [])
    for index, question in enumerate(questions, start=1):
        print(f"{index}.")
        pprint(question)

    print("\nLINKED RESEARCH RECORD IDS")
    research_ids = context.get("research_record_ids", [])
    for index, record_id in enumerate(research_ids, start=1):
        print(f"{index}. {record_id}")

    print("\nPREVIOUS RESEARCH REFERENCES")
    pprint(context.get("previous_research", []))

    print("\n" + "=" * 55)
    print("SESSION HISTORY INSPECTION COMPLETED")


if __name__ == "__main__":
    main()
