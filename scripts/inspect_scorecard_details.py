
from pprint import pprint

from database.mongodb import connect_to_mongodb


def main():
    client, db = connect_to_mongodb()

    try:
        print("\n========== SCORECARD DETAIL INSPECTION ==========")

        performance = db["intelligence_reports"].find_one(
            {
                "analysis_type": "financial_performance",
                "report_status": "completed"
            }
        )

        print("\n1. FINANCIAL PERFORMANCE STRUCTURE")

        if performance:
            for field in [
                "current_period",
                "comparison_period",
                "growth_analysis",
                "profitability_analysis",
                "business_insights",
                "source_references"
            ]:
                print(f"\n{field}:")
                pprint(performance.get(field), sort_dicts=False)
        else:
            print("No completed financial performance report found.")

        anomaly = db["intelligence_reports"].find_one(
            {"report_type": "financial_anomaly_detection"}
        )

        print("\n2. ANOMALY SUMMARY")
        if anomaly:
            pprint(anomaly.get("summary"), sort_dicts=False)
            print("\nAnomaly finding structure:")
            for finding in anomaly.get("findings", []):
                pprint(
                    {
                        "finding_id": finding.get("finding_id"),
                        "severity": finding.get("severity"),
                        "category": finding.get("category"),
                        "status": finding.get("status"),
                        "metrics": finding.get("metrics"),
                        "indicator_values": finding.get("indicator_values")
                    },
                    sort_dicts=False
                )

        strategic = list(
            db["intelligence_reports"].find(
                {
                    "report_type": "strategic_change_tracker",
                    "report_status": "completed",
                    "analysis_version": "1.3.0"
                }
            ).sort("created_at", 1)
        )

        print("\n3. STRATEGIC FINDING STRUCTURE")
        for report in strategic:
            print("\nComparison:", report.get("comparison_period"))

            for finding in report.get("findings", []):
                print(
                    "Category:", finding.get("category"),
                    "| Classification:", finding.get("classification"),
                    "| Current evidence:",
                    len(finding.get("current_evidence", [])),
                    "| Previous evidence:",
                    len(finding.get("previous_evidence", []))
                )

        print("\n========== INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
