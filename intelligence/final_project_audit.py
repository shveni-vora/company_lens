"""
Read-only final acceptance audit for the Company Lens 57-company project.

This script performs database reads only. It does not update statuses, create
indexes, delete data, or trigger any pipeline.
"""
from collections import Counter

from database.mongodb import connect_to_mongodb
from database.project_scope import (
    PROJECT_COMPANY_LIMIT,
    PROJECT_SCOPE_ID,
    get_project_companies,
)


def count_by(collection, field, query):
    return Counter({
        item["_id"] or "not_recorded": item["count"]
        for item in collection.aggregate([
            {"$match": query},
            {"$group": {"_id": "$" + field, "count": {"$sum": 1}}},
        ])
    })


def main():
    client, db = connect_to_mongodb()
    try:
        companies = get_project_companies(db)
        symbols = [
            item["symbol"] for item in companies
            if item.get("symbol")
        ]
        scoped = {"company_symbol": {"$in": symbols}}

        print("\n========== COMPANY LENS FINAL ACCEPTANCE AUDIT ==========")
        print("Project scope:", PROJECT_SCOPE_ID)
        print("Expected cohort size:", PROJECT_COMPANY_LIMIT)
        print("Actual cohort size:", len(symbols))
        print("Cohort symbols:", ", ".join(symbols))

        print("\n--- Company processing stages ---")
        for company in companies:
            stages = company.get("nifty100_pipeline", {})
            print(
                f"{company.get('symbol', 'UNKNOWN'):14} "
                f"discovery={stages.get('discovery_status', 'not recorded'):24} "
                f"download={stages.get('download_status', 'not recorded'):12} "
                f"extraction={stages.get('extraction_status', 'not recorded'):12} "
                f"strategic={stages.get('strategic_status', 'not recorded')}"
            )

        print("\n--- Filing lifecycle ---")
        print("Filings in cohort:", db.filings.count_documents(scoped))
        print("Document status:", dict(count_by(db.filings, "document_status", scoped)))
        print("Extraction status:", dict(count_by(db.filings, "extraction_status", scoped)))

        print("\n--- Financial evidence ---")
        print("Financial records:", db.financial_data.count_documents(scoped))
        print("Financial validation:", dict(count_by(db.financial_data, "validation_status", scoped)))
        print(
            "Companies with financial records:",
            len(set(db.financial_data.distinct("company_symbol", scoped))),
        )
        print("Extracted evidence records:", db.extracted_evidence.count_documents(scoped))
        print("Evidence validation:", dict(count_by(db.extracted_evidence, "validation_status", scoped)))
        print(
            "Companies with page text:",
            len(set(db.document_pages.distinct("company_symbol", scoped))),
        )
        print("Page records:", db.document_pages.count_documents(scoped))

        print("\n--- Company-level intelligence reports ---")
        report_types = (
            "financial_performance",
            "financial_anomaly_detection",
            "strategic_change_tracker",
        )
        for report_type in report_types:
            identifier = "analysis_type" if report_type == "financial_performance" else "report_type"
            query = {identifier: report_type, **scoped}
            docs = list(db.intelligence_reports.find(
                query, {"company_symbol": 1, "_id": 0}
            ))
            covered = sorted({
                item.get("company_symbol") for item in docs
                if item.get("company_symbol")
            })
            print(
                f"{report_type}: reports={len(docs)}, "
                f"companies={len(covered)}/{len(symbols)}"
            )

        print("\n--- Portfolio reports ---")
        scorecard = db.intelligence_reports.find_one({
            "report_type": "company_intelligence_scorecard",
            "scope": PROJECT_SCOPE_ID,
        })
        radar = db.intelligence_reports.find_one({
            "report_type": "cross_company_opportunity_radar",
            "scope": PROJECT_SCOPE_ID,
        })
        graph = db.intelligence_reports.find_one({
            "report_type": "evidence_graph",
            "scope": PROJECT_SCOPE_ID,
        })

        if scorecard:
            summary = scorecard.get("summary", {})
            print(
                "Scorecard:",
                f"scope={scorecard.get('scope')}",
                f"rows={len(scorecard.get('scorecards', []))}",
                f"registered={summary.get('registered_companies')}",
                f"scored={summary.get('scored_companies')}",
                f"partial={summary.get('partial_data_companies')}",
                f"insufficient={summary.get('insufficient_data_companies')}",
            )
        else:
            print("Scorecard: NOT GENERATED for the final project scope")

        if radar:
            coverage = radar.get("coverage", {})
            print(
                "Opportunity Radar:",
                f"registered={coverage.get('registered_companies', coverage.get('registered_company_count'))}",
                f"participating={coverage.get('participating_company_count')}",
                f"themes={coverage.get('opportunity_theme_count')}",
                f"status={radar.get('overall_status')}",
            )
        else:
            print("Opportunity Radar: NOT GENERATED for the final project scope")

        if graph:
            summary = graph.get("summary", {})
            print(
                "Evidence Graph:",
                f"registered={summary.get('registered_companies')}",
                f"with_evidence={summary.get('companies_with_evidence')}",
                f"nodes={summary.get('total_nodes', summary.get('nodes'))}",
                f"edges={summary.get('total_edges', summary.get('edges'))}",
            )
        else:
            print("Evidence Graph: NOT GENERATED for the final project scope")

        print("\n--- Research quality and session memory ---")
        research_query = {
            "$or": [
                scoped,
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]
        }
        print("Research records:", db.research_queries.count_documents(research_query))
        print(
            "Records with quality evaluation:",
            db.research_queries.count_documents({
                **research_query,
                "quality_evaluation": {"$exists": True},
            }),
        )
        print("Research sessions:", db.research_sessions.count_documents(research_query))

        print("\n--- Agent Task Ledger ---")
        task_query = {
            "$or": [
                scoped,
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]
        }
        print("Tasks in project scope:", db.agent_tasks.count_documents(task_query))
        print("Task status:", dict(count_by(db.agent_tasks, "status", task_query)))

        print("\n--- Acceptance warnings ---")
        warnings = []
        if len(symbols) != PROJECT_COMPANY_LIMIT:
            warnings.append("Project cohort does not contain exactly 57 companies.")
        if db.financial_data.count_documents({
            **scoped,
            "validation_status": "validated",
            "superseded_at": {"$exists": False},
        }) == 0:
            warnings.append("No validated, non-superseded financial records exist in the project cohort.")
        if not scorecard or len(scorecard.get("scorecards", [])) != len(symbols):
            warnings.append("Scorecard does not yet contain exactly one row for every cohort company.")
        if not radar:
            warnings.append("Opportunity Radar has not been generated for the project scope.")
        if not graph:
            warnings.append("Evidence Graph has not been generated for the project scope.")
        if warnings:
            for warning in warnings:
                print("WARNING:", warning)
        else:
            print("No structural coverage warnings detected. Review the counts above before sign-off.")

        print("\nREAD-ONLY AUDIT COMPLETE")
        print("No database records were modified.")
        print("==========================================================")
    finally:
        client.close()


if __name__ == "__main__":
    main()
