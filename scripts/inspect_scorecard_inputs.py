
from pprint import pprint

from database.mongodb import connect_to_mongodb


def main():
    client, db = connect_to_mongodb()

    try:
        print("\n========== SCORECARD INPUT SCHEMA ==========")

        print("\n1. VALIDATED FINANCIAL RECORDS")

        records = list(
            db["financial_data"].find(
                {
                    "company_symbol": "RELIANCE",
                    "validation_status": "validated"
                },
                {"_id": 0}
            ).limit(4)
        )

        for record in records:
            pprint(record, sort_dicts=False)

        print("\n2. DISTINCT FINANCIAL RECORD FIELDS")
        sample = db["financial_data"].find_one(
            {"validation_status": "validated"}
        )
        if sample:
            print(sorted(sample.keys()))

        print("\n3. FINANCIAL PERFORMANCE REPORT")
        performance = db["intelligence_reports"].find_one(
            {"analysis_type": "financial_performance"}
        )
        if performance:
            print("Report status:", performance.get("report_status"))
            print("Analysis version:", performance.get("analysis_version"))
            print("Available fields:", sorted(performance.keys()))
            print("\nGrowth analysis:")
            pprint(performance.get("growth_analysis"), sort_dicts=False)
            print("\nProfitability analysis:")
            pprint(performance.get("profitability_analysis"), sort_dicts=False)
        else:
            print("No report found.")

        print("\n4. STRATEGIC EVIDENCE SAMPLE")
        strategic = db["intelligence_reports"].find_one(
            {
                "report_type": "strategic_change_tracker",
                "analysis_version": "1.3.0",
                "report_status": "completed"
            }
        )

        if strategic:
            for finding in strategic.get("findings", []):
                if finding.get("current_evidence"):
                    print("\nCategory:", finding.get("category"))
                    print("Classification:", finding.get("classification"))
                    print("Evidence sample:")
                    pprint(
                        finding["current_evidence"][0],
                        sort_dicts=False
                    )
                    break
        else:
            print("No accepted strategic report found.")

        print("\n========== INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
