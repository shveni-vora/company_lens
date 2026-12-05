"""
Generalized financial anomaly screening for the 57-company project cohort.

Consumes the generalized Financial Intelligence report. Signals are
deterministic screening flags, not proof of misconduct or forecasts.
"""
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_symbols

ANALYSIS_VERSION = "2.0.0"


def _growth(report, metric):
    return (
        report.get("growth_analysis", {})
        .get(metric, {})
        .get("percentage_change")
    )


def _evidence(report, metrics):
    wanted = set(metrics)
    return [
        {
            "source_url": source.get("source_url"),
            "document_sha256": source.get("document_sha256"),
            "pdf_page_number": source.get("pdf_page_number", source.get("pdf_page_index")),
            "page_number_convention": source.get("page_number_convention"),
            "printed_page_number": source.get("printed_page_number"),
            "period": source.get("period"),
            "source_excerpt": source.get("source_excerpt"),
            "validation_status": source.get("validation_status"),
            "metrics": sorted(wanted.intersection(source.get("supporting_metrics", []))),
        }
        for source in report.get("source_references", [])
        if wanted.intersection(source.get("supporting_metrics", []))
    ]


def build_anomaly_report(performance_report):
    if not performance_report or performance_report.get("report_status") != "generated":
        return {
            "report_type": "financial_anomaly_detection",
            "analysis_version": ANALYSIS_VERSION,
            "company_symbol": (
                performance_report.get("company_symbol")
                if performance_report else None
            ),
            "report_status": "insufficient_data",
            "input_validation_status": "insufficient_data",
            "findings": [],
            "limitations": [
                "A generated generalized financial performance report is required."
            ],
            "generated_at": datetime.now(timezone.utc),
        }

    revenue = _growth(performance_report, "revenue_from_operations")
    expenses = _growth(performance_report, "total_expenses")
    other_income = _growth(performance_report, "other_income")
    pat = _growth(performance_report, "profit_after_tax")
    margin_change = (
        performance_report.get("profitability_analysis", {})
        .get("net_profit_margin", {})
        .get("percentage_point_change")
    )

    findings = []

    def add(finding_id, category, severity, title, observation, interpretation, metrics):
        findings.append({
            "finding_id": finding_id,
            "category": category,
            "severity": severity,
            "title": title,
            "observation": observation,
            "interpretation": interpretation,
            "status": "requires_review",
            "metrics": metrics,
            "evidence": _evidence(performance_report, metrics),
            "review_required": True,
        })

    if revenue is not None and revenue <= -5:
        add(
            "REV_001", "REVENUE",
            "HIGH" if revenue <= -10 else "MEDIUM",
            "Revenue declined",
            f"Revenue from operations changed by {revenue:+.2f}% year over year.",
            "Review business volume, pricing, product mix, and the reporting context before interpreting the decline.",
            ["revenue_from_operations"],
        )

    if expenses is not None and revenue is not None and expenses - revenue >= 5:
        gap = expenses - revenue
        add(
            "COST_001", "COST_PRESSURE",
            "MEDIUM" if gap >= 10 else "WATCHLIST",
            "Expenses grew faster than revenue",
            f"Expenses changed by {expenses:+.2f}% versus revenue growth of {revenue:+.2f}%.",
            "The divergence may indicate cost pressure. Review expense composition and operating segments.",
            ["total_expenses", "revenue_from_operations"],
        )

    if other_income is not None and revenue is not None and other_income >= 25 and other_income - revenue >= 15:
        add(
            "INC_001", "OTHER_INCOME", "WATCHLIST",
            "Other income grew much faster than revenue",
            f"Other income changed by {other_income:+.2f}% versus revenue growth of {revenue:+.2f}%.",
            "Review the composition and recurrence of other income.",
            ["other_income", "revenue_from_operations"],
        )

    if pat is not None and revenue is not None and pat < -2 and revenue > 0:
        add(
            "PROFIT_001", "PROFITABILITY", "HIGH",
            "Profit declined despite revenue growth",
            f"Revenue changed by {revenue:+.2f}% while profit after tax changed by {pat:+.2f}%.",
            "Investigate expenses, margins, financing costs, taxes and other reported factors.",
            ["revenue_from_operations", "profit_after_tax"],
        )

    if margin_change is not None and margin_change <= -1:
        add(
            "MARGIN_001", "PROFITABILITY",
            "HIGH" if margin_change <= -3 else "MEDIUM",
            "Net profit margin deteriorated",
            f"Net profit margin changed by {margin_change:+.2f} percentage points.",
            "Review cost structure and reported business factors. A single-period movement is not proof of a persistent trend.",
            ["revenue_from_operations", "profit_after_tax"],
        )

    if pat is not None and revenue is not None and pat - revenue >= 5:
        add(
            "PROFIT_002", "POSITIVE_DIVERGENCE", "POSITIVE",
            "Profit growth outpaced revenue growth",
            f"Profit after tax changed by {pat:+.2f}% versus revenue growth of {revenue:+.2f}%.",
            "This favourable divergence warrants review of margin movement and underlying drivers.",
            ["revenue_from_operations", "profit_after_tax"],
        )

    if margin_change is not None and margin_change >= 1:
        add(
            "MARGIN_002", "POSITIVE_DIVERGENCE", "POSITIVE",
            "Net profit margin improved",
            f"Net profit margin changed by {margin_change:+.2f} percentage points.",
            "This is a favourable movement in reported figures; investigate the underlying drivers.",
            ["revenue_from_operations", "profit_after_tax"],
        )

    counts = {
        "total_findings": len(findings),
        "high": sum(item["severity"] == "HIGH" for item in findings),
        "medium": sum(item["severity"] == "MEDIUM" for item in findings),
        "watchlist": sum(item["severity"] == "WATCHLIST" for item in findings),
        "positive_divergences": sum(item["severity"] == "POSITIVE" for item in findings),
    }

    return {
        "company_symbol": performance_report["company_symbol"],
        "report_type": "financial_anomaly_detection",
        "analysis_version": ANALYSIS_VERSION,
        "report_status": "completed",
        "current_period": performance_report.get("current_period"),
        "comparison_period": performance_report.get("comparison_period"),
        "consolidation": performance_report.get("consolidation"),
        "input_validation_status": performance_report.get("input_validation_status"),
        "analysis_method": "generalized_deterministic_rule_based_screening",
        "generated_at": datetime.now(timezone.utc),
        "summary": counts,
        "indicators": {
            "revenue_growth_pct": revenue,
            "expense_growth_pct": expenses,
            "other_income_growth_pct": other_income,
            "profit_after_tax_growth_pct": pat,
            "net_margin_change_percentage_points": margin_change,
        },
        "findings": findings,
        "scope": PROJECT_SCOPE_ID,
        "limitations": [
            "Findings are screening signals, not proof of misconduct.",
            "The rules compare the two most recent comparable validated reporting periods available.",
            "Industry benchmarks, segment-level diagnostics and cash-flow forensic tests are not included.",
            "A human review of the cited source documents is required.",
            "No finding does not establish that no risk exists; coverage depends on available validated metrics.",
        ],
    }


def persist_anomaly_report(db, report):
    if report.get("report_status") != "completed":
        return None
    key = {
        "company_symbol": report["company_symbol"],
        "report_type": "financial_anomaly_detection",
        "analysis_version": ANALYSIS_VERSION,
        "current_period": report.get("current_period"),
        "comparison_period": report.get("comparison_period"),
        "consolidation": report.get("consolidation"),
        "scope": PROJECT_SCOPE_ID,
    }
    return db.intelligence_reports.replace_one(key, report, upsert=True)


def generate_project_anomaly_reports():
    client, db = connect_to_mongodb()
    try:
        symbols = get_project_symbols(db)
        generated = 0
        insufficient = 0
        for index, symbol in enumerate(symbols, start=1):
            performance = db.intelligence_reports.find_one(
                {
                    "company_symbol": symbol,
                    "analysis_type": "financial_performance",
                    "analysis_version": "2.0.0",
                    "scope": PROJECT_SCOPE_ID,
                    "report_status": "generated",
                },
                sort=[("generated_at", -1)],
            )
            report = build_anomaly_report(performance)
            if report.get("report_status") == "completed":
                persist_anomaly_report(db, report)
                generated += 1
            else:
                insufficient += 1
            print(f"[{index}/{len(symbols)}] {symbol}: {report.get('report_status')}")
        print("Cohort companies:", len(symbols))
        print("Anomaly reports generated:", generated)
        print("Insufficient financial inputs:", insufficient)
    finally:
        client.close()


if __name__ == "__main__":
    generate_project_anomaly_reports()
