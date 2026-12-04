
from pprint import pprint

from database.mongodb import connect_to_mongodb


def main():
    client, db = connect_to_mongodb()

    try:
        report = db["intelligence_reports"].find_one({
            "report_type": "company_intelligence_scorecard",
            "analysis_version": "1.0.0",
            "scope": "nifty100_registry",
        })

        if not report:
            print("Scorecard report not found.")
            return

        print("\n========== SAVED SCORECARD ==========")

        pprint(report.get("summary"), sort_dicts=False)

        reliance = next(
            (
                item for item in report.get("scorecards", [])
                if item.get("company_symbol") == "RELIANCE"
            ),
            None
        )

        print("\nRELIANCE SCORECARD")
        pprint(reliance, sort_dicts=False)

        print("\nREPORT COUNT")
        print(
            db["intelligence_reports"].count_documents({
                "report_type": "company_intelligence_scorecard",
                "analysis_version": "1.0.0",
                "scope": "nifty100_registry",
            })
        )

        print("\n========== VERIFICATION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
