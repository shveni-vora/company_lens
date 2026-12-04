
from database.mongodb import connect_to_mongodb


def main():
    client, db = connect_to_mongodb()

    try:
        print("\n========== SCORECARD DATA READINESS ==========")

        # 1. Validated financial metrics
        financial_records = list(
            db["financial_data"].find(
                {"validation_status": "validated"},
                {
                    "_id": 0,
                    "company_symbol": 1,
                    "metric": 1,
                    "metric_value": 1,
                    "unit": 1,
                    "validation_status": 1,
                    "document_url": 1,
                    "page_number": 1,
                    "printed_page_number": 1
                }
            ).limit(5)
        )

        financial_count = db["financial_data"].count_documents(
            {"validation_status": "validated"}
        )

        print("\n1. VALIDATED FINANCIAL DATA")
        print("Validated records:", financial_count)

        for record in financial_records:
            print(record)

        # 2. Financial performance reports
        performance_reports = list(
            db["intelligence_reports"].find(
                {"analysis_type": "financial_performance"},
                {"_id": 0}
            ).limit(2)
        )

        # Fallback for schemas using report_type
        if not performance_reports:
            performance_reports = list(
                db["intelligence_reports"].find(
                    {"report_type": "financial_performance"},
                    {"_id": 0}
                ).limit(2)
            )

        print("\n2. FINANCIAL PERFORMANCE REPORTS")
        print("Reports found:", len(performance_reports))

        for report in performance_reports:
            print("Fields:", list(report.keys()))
            print("Company:", report.get("company_symbol"))
            print("Summary:", report.get("summary"))
            print("Insights:", report.get("insights"))

        # 3. Financial anomaly reports
        anomaly_reports = list(
            db["intelligence_reports"].find(
                {"report_type": "financial_anomaly_detection"},
                {"_id": 0}
            ).limit(2)
        )

        print("\n3. FINANCIAL ANOMALY REPORTS")
        print("Reports found:", len(anomaly_reports))

        for report in anomaly_reports:
            print("Fields:", list(report.keys()))
            print("Company:", report.get("company_symbol"))
            print("Summary:", report.get("summary"))
            print("Findings:", report.get("findings"))

        # 4. Accepted Strategic Change Tracker reports
        strategic_reports = list(
            db["intelligence_reports"].find(
                {
                    "report_type": "strategic_change_tracker",
                    "report_status": "completed",
                    "analysis_version": "1.3.0"
                },
                {"_id": 0}
            ).limit(2)
        )

        print("\n4. STRATEGIC CHANGE TRACKER REPORTS")
        print("Accepted v1.3.0 reports:", len(strategic_reports))

        for report in strategic_reports:
            print("Fields:", list(report.keys()))
            print("Company:", report.get("company_symbol"))
            print("Periods:", report.get("previous_period"), "->",
                  report.get("current_period"))
            print("Findings count:", len(report.get("findings", [])))

        # 5. Coverage
        print("\n5. COMPANY COVERAGE")
        print(
            "Registered companies:",
            db["companies"].count_documents({})
        )
        print(
            "Companies with validated financial data:",
            len(db["financial_data"].distinct(
                "company_symbol",
                {"validation_status": "validated"}
            ))
        )
        print(
            "Companies with accepted strategic reports:",
            len(db["intelligence_reports"].distinct(
                "company_symbol",
                {
                    "report_type": "strategic_change_tracker",
                    "report_status": "completed",
                    "analysis_version": "1.3.0"
                }
            ))
        )

        print("\n========== INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
