"""
One-command financial and portfolio intelligence refresh for the final cohort.

Default mode is read-only and previews candidate coverage.
Pass --write only after MongoDB write access has been restored. The write
workflow is ordered: PDF candidates -> evidence validation -> performance
reports -> anomaly reports -> research-quality evaluations -> portfolio
scorecard/radar/evidence graph.

This script does not rerun filing discovery, downloads or PDF page extraction.
The slow Strategic Change Tracker is optional via --include-strategic.
"""
import argparse
from collections import Counter

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_symbols
from pipeline.generalized_financial_extractor import (
    build_candidates,
    persist_candidates,
)
from pipeline.generalized_financial_validator import validate_company
from intelligence.generalized_financial_intelligence import (
    build_company_analysis,
    persist_analysis,
)
from intelligence.generalized_financial_anomaly_detector import (
    build_anomaly_report,
    persist_anomaly_report,
)


def evaluate_research_quality(db, symbols):
    from intelligence.research_quality_evaluator import evaluate_research_record

    query = {
        "$or": [
            {"company_symbol": {"$in": symbols}},
            {"company_symbol": {"$exists": False}},
            {"company_symbol": None},
        ]
    }
    evaluated = 0
    failed = 0
    for record in db.research_queries.find(query):
        try:
            evaluation = evaluate_research_record(record)
            db.research_queries.update_one(
                {"_id": record["_id"]},
                {
                    "$set": {
                        "quality_evaluation": evaluation,
                        "quality_evaluated_at": evaluation["evaluated_at"],
                    }
                },
            )
            evaluated += 1
        except Exception as error:
            failed += 1
            print(
                "Research quality evaluation skipped for record",
                record.get("_id"),
                f"({type(error).__name__}: {error})",
            )
    return {"evaluated": evaluated, "failed": failed}


def run_project_intelligence(write=False, include_strategic=False):
    client, db = connect_to_mongodb()
    try:
        symbols = get_project_symbols(db)
        candidates, page_status = build_candidates(db, symbols)

        print("\n========== 57-COMPANY INTELLIGENCE REFRESH ==========")
        print("Scope:", PROJECT_SCOPE_ID)
        print("Companies in scope:", len(symbols))
        print("Pages evaluated:", sum(page_status.values()))
        print("Page outcomes:", dict(page_status))
        print("Financial candidate values:", len(candidates))
        print(
            "Companies with candidates:",
            len({item["company_symbol"] for item in candidates}),
        )
        print(
            "Existing validated financial records:",
            db.financial_data.count_documents({
                "company_symbol": {"$in": symbols},
                "validation_status": "validated",
                "superseded_at": {"$exists": False},
            }),
        )

        if not write:
            strategic_summary = None
            if include_strategic:
                from intelligence.strategic_change_tracker import run_strategic_change_tracker
                strategic_summary = run_strategic_change_tracker(
                    db=db,
                    persist=False,
                )
            print("\nREAD-ONLY PREVIEW COMPLETE.")
            print("No database records were modified.")
            if include_strategic:
                print("Strategic tracker summary:", {
                    key: value for key, value in strategic_summary.items()
                    if key != "company_results"
                })
            print("Re-run with --write only after MongoDB writes are restored.")
            return {
                "companies": len(symbols),
                "candidates": len(candidates),
                "page_outcomes": dict(page_status),
                "strategic_summary": strategic_summary,
                "written": False,
            }

        persisted = persist_candidates(db, candidates)
        print("\nPending candidates persisted:", persisted)

        validation_totals = Counter()
        for index, symbol in enumerate(symbols, start=1):
            result = validate_company(db, symbol, persist=True)
            for key in ("candidates", "validated", "pending_review", "rejected"):
                validation_totals[key] += result.get(key, 0)
            print(
                f"[{index}/{len(symbols)}] {symbol}: "
                f"validated={result.get('validated', 0)} "
                f"pending_review={result.get('pending_review', 0)} "
                f"rejected={result.get('rejected', 0)}"
            )

        performance_generated = 0
        anomaly_generated = 0
        for index, symbol in enumerate(symbols, start=1):
            performance = build_company_analysis(db, symbol)
            if performance.get("report_status") == "generated":
                persist_analysis(db, performance)
                performance_generated += 1
                anomaly = build_anomaly_report(performance)
                if anomaly.get("report_status") == "completed":
                    persist_anomaly_report(db, anomaly)
                    anomaly_generated += 1
            print(
                f"Analysis [{index}/{len(symbols)}] {symbol}: "
                f"{performance.get('report_status')}"
            )

        quality_summary = evaluate_research_quality(db, symbols)

        strategic_summary = None
        if include_strategic:
            from intelligence.strategic_change_tracker import run_strategic_change_tracker
            strategic_summary = run_strategic_change_tracker(
                db=db,
                persist=write,
            )

        print("\nFinancial validation totals:", dict(validation_totals))
        print("Performance reports generated:", performance_generated)
        print("Anomaly reports generated:", anomaly_generated)
        print("Research quality evaluation:", quality_summary)
        if strategic_summary is not None:
            print("Strategic tracker summary:", {
                key: value for key, value in strategic_summary.items()
                if key != "company_results"
            })
    finally:
        client.close()

    # Portfolio generators open their own managed MongoDB connections.
    from intelligence.company_intelligence_scorecard import (
        generate_company_intelligence_scorecard,
    )
    from intelligence.cross_company_opportunity_radar import (
        generate_cross_company_radar,
    )
    from intelligence.evidence_graph import generate_evidence_graph

    print("\n========== PORTFOLIO INTELLIGENCE REFRESH ==========")
    generate_company_intelligence_scorecard()
    generate_cross_company_radar()
    generate_evidence_graph()
    print("\n57-company intelligence refresh completed.")
    return {
        "companies": len(symbols),
        "financial_candidates": len(candidates),
        "page_outcomes": dict(page_status),
        "validation": dict(validation_totals),
        "performance_reports_generated": performance_generated,
        "anomaly_reports_generated": anomaly_generated,
        "research_quality": quality_summary,
        "strategic_summary": strategic_summary,
        "written": True,
    }


def main():
    parser = argparse.ArgumentParser(
        description="Preview or refresh generalized Company Lens intelligence."
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Persist pending candidates, validation, company and portfolio reports.",
    )
    parser.add_argument(
        "--include-strategic",
        action="store_true",
        help="Also run the slower Strategic Change Tracker across the 57-company cohort.",
    )
    args = parser.parse_args()
    run_project_intelligence(
        write=args.write,
        include_strategic=args.include_strategic,
    )


if __name__ == "__main__":
    main()
