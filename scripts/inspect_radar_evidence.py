
from pprint import pprint
from database.mongodb import connect_to_mongodb


def preview_document(document, max_string=350):
    """Print a readable preview without dumping huge documents."""

    if not document:
        print("No document found.")
        return

    for key, value in document.items():
        if key == "_id":
            continue

        print(f"\n{key}:")

        if isinstance(value, str):
            print(value[:max_string])
        elif isinstance(value, list):
            print(f"List containing {len(value)} items")
            if value:
                pprint(value[0], depth=4)
        elif isinstance(value, dict):
            pprint(value, depth=4)
        else:
            print(value)


def main():
    client, db = connect_to_mongodb()

    try:
        print("\n========== STRATEGIC REPORT SAMPLE ==========")

        strategic_report = db["intelligence_reports"].find_one(
            {"report_type": "strategic_change_tracker"}
        )

        if strategic_report:
            preview_document(strategic_report)
        else:
            print("No Strategic Change Tracker report found.")

        print("\n========== VALIDATED FINANCIAL RECORD SAMPLE ==========")

        financial_record = db["financial_data"].find_one(
            {
                "company_symbol": "RELIANCE",
                "validation_status": "validated"
            }
        )

        if financial_record:
            preview_document(financial_record)
        else:
            print("No validated financial record found.")

        print("\n========== EXTRACTED EVIDENCE SAMPLE ==========")

        evidence_record = db["extracted_evidence"].find_one(
            {"company_symbol": "RELIANCE"}
        )

        if evidence_record:
            preview_document(evidence_record)
        else:
            print("No extracted evidence found.")

        print("\n========== INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
