
from database.mongodb import connect_to_mongodb


ANALYSIS_VERSION = "1.2.0"
REPORT_TYPE = "strategic_change_tracker"


def main():
    client, db = connect_to_mongodb()

    try:
        reports = list(
            db.intelligence_reports.find({
                "report_type": REPORT_TYPE,
                "analysis_version": ANALYSIS_VERSION,
                "company_symbol": "RELIANCE",
            }).sort("comparison_period", 1)
        )

        print("\n========== V1.2 EVIDENCE INSPECTION ==========")
        print("Reports found:", len(reports))

        for report in reports:
            print("\n" + "=" * 75)
            print("COMPARISON:", report.get("comparison_period"))
            print("=" * 75)

            for finding in report.get("findings", []):
                category = finding.get("category")

                print("\nCATEGORY:", category)
                print(
                    "CLASSIFICATION:",
                    finding.get("classification")
                )

                print(
                    "PREVIOUS EVIDENCE PAGES:",
                    finding.get("previous_evidence_page_count")
                )

                print(
                    "CURRENT EVIDENCE PAGES:",
                    finding.get("current_evidence_page_count")
                )

                for period_name in [
                    "previous",
                    "current",
                ]:
                    evidence_items = finding.get(
                        f"{period_name}_evidence",
                        []
                    )

                    print(f"\n  {period_name.upper()} PERIOD")

                    if not evidence_items:
                        print("  No representative evidence.")
                        continue

                    for item in evidence_items:
                        print(
                            "\n  PDF PAGE:",
                            item.get("pdf_page_number")
                        )

                        print(
                            "  STRENGTH:",
                            item.get("evidence_strength")
                        )

                        print(
                            "  SCORE:",
                            item.get("relevance_score")
                        )

                        print(
                            "  STRONG TERMS:",
                            item.get("strong_matched_terms")
                        )

                        print(
                            "  SUPPORT TERMS:",
                            item.get("supporting_matched_terms")
                        )

                        print(
                            "  ACTION INDICATORS:",
                            item.get("action_indicators")
                        )

                        for excerpt in item.get(
                            "source_excerpts",
                            []
                        ):
                            print("  EVIDENCE:", excerpt)

        print("\n========== INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
