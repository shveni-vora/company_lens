
from pprint import pprint

from database.mongodb import connect_to_mongodb


REPORT_TYPE = "strategic_change_tracker"
ANALYSIS_VERSION = "1.3.0"
COMPANY_SYMBOL = "RELIANCE"

MAX_EVIDENCE_PER_SIDE = 2
MAX_EXCERPTS_PER_EVIDENCE = 2


def print_evidence(evidence, label):
    print(f"\n      [{label}]")
    
    if not evidence:
        print("      No evidence stored.")
        return

    for index, item in enumerate(
        evidence[:MAX_EVIDENCE_PER_SIDE], start=1
    ):
        print(f"\n      Evidence {index}")
        print("      " + "-" * 45)

        fields = [
            "financial_year",
            "pdf_page_number",
            "pdf_page_region",
            "evidence_strength",
            "relevance_score",
            "raw_relevance_score",
            "qualified_passage_count",
            "strategic_section_context",
            "match_count",
        ]

        for field in fields:
            if field in item:
                print(f"      {field}: {item[field]}")

        print("\n      Matched terms:")
        print("      Strong:", item.get("strong_matched_terms", []))
        print("      Supporting:", item.get("supporting_matched_terms", []))
        print("      Actions:", item.get("action_indicators", []))

        print("\n      Source URL:")
        print("      ", item.get("document_url", "Not available"))

        excerpts = item.get("source_excerpts", [])

        print("\n      SOURCE EXCERPTS:")

        if excerpts:
            for excerpt_index, excerpt in enumerate(
                excerpts[:MAX_EXCERPTS_PER_EVIDENCE], start=1
            ):
                print(f"\n      Excerpt {excerpt_index}:")
                pprint(excerpt, width=110, depth=5)
        else:
            print("      No source excerpts available.")

            details = item.get("passage_details", [])

            if details:
                print("\n      PASSAGE DETAILS:")
                pprint(
                    details[:MAX_EXCERPTS_PER_EVIDENCE],
                    width=110,
                    depth=5
                )


def inspect_reports():
    client, db = connect_to_mongodb()

    try:
        collection = db["intelligence_reports"]

        reports = list(
            collection.find({
                "report_type": REPORT_TYPE,
                "analysis_version": ANALYSIS_VERSION,
                "company_symbol": COMPANY_SYMBOL
            }).sort("comparison_period", 1)
        )

        print("\n========== STRATEGIC TRACKER V1.3 AUDIT ==========")
        print("Company:", COMPANY_SYMBOL)
        print("Version:", ANALYSIS_VERSION)
        print("Comparison reports:", len(reports))

        if not reports:
            print("No matching reports found.")
            return

        for report_index, report in enumerate(reports, start=1):

            print("\n" + "=" * 75)
            print(f"COMPARISON REPORT {report_index}")
            print("=" * 75)

            print("Period:", report.get("comparison_period"))
            print("Status:", report.get("report_status"))
            print("Input validation:", report.get("input_validation_status"))

            summary = report.get("summary", {})

            print("\nClassification summary:")
            pprint(summary, width=110)

            findings = report.get("findings", [])

            print("\nTotal category findings:", len(findings))

            for finding in findings:

                print("\n" + "-" * 75)
                print("CATEGORY:", finding.get("category"))
                print("CLASSIFICATION:", finding.get("classification"))
                print("REVIEW REQUIRED:", finding.get("review_required"))

                print("\nExplanation:")
                print(finding.get("explanation", "Not available"))

                print("\nPrevious evidence strength:")
                pprint(finding.get("previous_evidence_strength", {}))

                print("\nCurrent evidence strength:")
                pprint(finding.get("current_evidence_strength", {}))

                print_evidence(
                    finding.get("previous_evidence", []),
                    f"PREVIOUS PERIOD: {finding.get('previous_period')}"
                )

                print_evidence(
                    finding.get("current_evidence", []),
                    f"CURRENT PERIOD: {finding.get('current_period')}"
                )

            print("\n" + "=" * 75)
            print("END OF COMPARISON REPORT")
            print("=" * 75)

        print("\n========== AUDIT INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    inspect_reports()
