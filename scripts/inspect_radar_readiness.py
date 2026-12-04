
from database.mongodb import connect_to_mongodb


def show_company_distribution(collection, field):
    """Display record counts grouped by company."""

    pipeline = [
        {
            "$group": {
                "_id": f"${field}",
                "records": {"$sum": 1}
            }
        },
        {"$sort": {"records": -1}}
    ]

    results = list(collection.aggregate(pipeline))

    if not results:
        print("  No records found.")
        return

    for item in results[:15]:
        company = item.get("_id") or "Unassigned"
        print(f"  {company}: {item['records']} records")

    if len(results) > 15:
        print(f"  ... and {len(results) - 15} more")


def show_status_distribution(collection, field):
    """Display counts grouped by a status field."""

    pipeline = [
        {
            "$group": {
                "_id": {
                    "$ifNull": [f"${field}", "unassigned"]
                },
                "records": {"$sum": 1}
            }
        },
        {"$sort": {"records": -1}}
    ]

    for item in collection.aggregate(pipeline):
        print(f"  {item['_id']}: {item['records']}")


def inspect_radar_readiness():
    client, db = connect_to_mongodb()

    try:
        collections = set(db.list_collection_names())

        print("\n========== CROSS-COMPANY RADAR READINESS ==========")
        print("Database:", db.name)

        # 1. Company registry
        print("\n1. COMPANY REGISTRY")

        if "companies" in collections:
            companies = db["companies"]
            print("Registered companies:", companies.count_documents({}))
            show_company_distribution(companies, "symbol")
        else:
            print("Companies collection not found.")

        # 2. Filing records
        print("\n2. FILING RECORDS")

        if "filings" in collections:
            filings = db["filings"]
            print("Total discovered filings:", filings.count_documents({}))

            print("Company distribution:")
            show_company_distribution(filings, "company_symbol")

            print("Document status distribution:")
            show_status_distribution(filings, "document_status")
        else:
            print("Filings collection not found.")

        # 3. Extracted pages
        print("\n3. EXTRACTED DOCUMENT PAGES")

        if "document_pages" in collections:
            pages = db["document_pages"]
            print("Total extracted page records:", pages.count_documents({}))
            show_company_distribution(pages, "company_symbol")
        else:
            print("Document pages collection not found.")

        # 4. Financial records
        print("\n4. FINANCIAL DATA")

        if "financial_data" in collections:
            financial = db["financial_data"]

            print("Total financial records:", financial.count_documents({}))
            show_company_distribution(financial, "company_symbol")

            print("Validation status distribution:")
            show_status_distribution(financial, "validation_status")
        else:
            print("Financial data collection not found.")

        # 5. Extracted evidence
        print("\n5. EXTRACTED EVIDENCE")

        if "extracted_evidence" in collections:
            evidence = db["extracted_evidence"]

            print("Total evidence records:", evidence.count_documents({}))
            show_company_distribution(evidence, "company_symbol")
        else:
            print("Extracted evidence collection not found.")

        # 6. Intelligence reports
        print("\n6. INTELLIGENCE REPORTS")

        if "intelligence_reports" in collections:
            reports = db["intelligence_reports"]

            print("Total intelligence reports:", reports.count_documents({}))
            print("Report distribution:")

            pipeline = [
                {
                    "$group": {
                        "_id": {
                            "$ifNull": [
                                "$report_type",
                                {
                                    "$ifNull": [
                                        "$analysis_type",
                                        {
                                            "$ifNull": [
                                                "$analysis_name",
                                                "unclassified"
                                            ]
                                        }
                                    ]
                                }
                            ]
                        },
                        "records": {"$sum": 1}
                    }
                },
                {"$sort": {"records": -1}}
            ]

            for item in reports.aggregate(pipeline):
                print(f"  {item['_id']}: {item['records']} reports")

            print("\nReport company distribution:")
            show_company_distribution(reports, "company_symbol")
        else:
            print("Intelligence reports collection not found.")

        print("\n========== READINESS INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    inspect_radar_readiness()
