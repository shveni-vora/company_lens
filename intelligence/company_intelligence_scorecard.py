
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_companies


ANALYSIS_VERSION = "1.2.0"
REPORT_TYPE = "company_intelligence_scorecard"

WEIGHTS = {
    "financial_performance": 0.40,
    "strategic_signals": 0.25,
    "risk_signals": 0.20,
    "evidence_quality": 0.15,
}

STRATEGIC_CATEGORIES = [
    "business_expansion",
    "capital_allocation",
    "strategic_priorities",
    "technology_innovation",
    "partnerships_acquisitions",
    "sustainability",
    "management_outlook",
]

STRENGTH_VALUES = {
    "high": 85,
    "moderate": 65,
    "low": 40,
}


def clamp(value, minimum=0, maximum=100):
    return max(minimum, min(maximum, value))


def growth_score(growth_pct):
    """
    Map percentage growth to a transparent 0-100 indicator.

    0% growth -> 50
    +25% growth -> 100
    -25% growth -> 0
    """
    return round(clamp(50 + (float(growth_pct) * 2)), 2)


def margin_score(change_pp):
    """
    Map margin movement to a 0-100 indicator.

    0 percentage-point change -> 50
    +2 percentage points -> 100
    -2 percentage points -> 0
    """
    return round(clamp(50 + (float(change_pp) * 25)), 2)


def calculate_financial_score(performance_report, financial_records):
    if not performance_report or not financial_records:
        return None, {
            "status": "insufficient_data",
            "reason": "Validated financial data or performance report missing."
        }

    if not all(
        record.get("validation_status") == "validated"
        and record.get("consolidation") == "consolidated"
        for record in financial_records
    ):
        return None, {
            "status": "insufficient_data",
            "reason": "Financial records failed eligibility checks."
        }

    growth = performance_report.get("growth_analysis", {})
    profitability = performance_report.get(
        "profitability_analysis", {}
    )

    revenue = growth.get("revenue_from_operations")
    pat = growth.get("profit_after_tax")
    margin = profitability.get("net_profit_margin")

    if not revenue or not pat or not margin:
        return None, {
            "status": "insufficient_data",
            "reason": "Required growth or profitability indicators missing."
        }

    revenue_growth = revenue.get("percentage_change")
    pat_growth = pat.get("percentage_change")
    margin_change = margin.get("percentage_point_change")

    if any(
        value is None
        for value in [revenue_growth, pat_growth, margin_change]
    ):
        return None, {
            "status": "insufficient_data",
            "reason": "One or more financial indicators are incomplete."
        }

    components = {
        "revenue_growth": growth_score(revenue_growth),
        "profit_growth": growth_score(pat_growth),
        "net_margin_movement": margin_score(margin_change),
    }

    score = round(
        components["revenue_growth"] * 0.30
        + components["profit_growth"] * 0.40
        + components["net_margin_movement"] * 0.30,
        2
    )

    return score, {
        "status": "available",
        "score": score,
        "components": components,
        "raw_indicators": {
            "revenue_growth_pct": revenue_growth,
            "profit_after_tax_growth_pct": pat_growth,
            "net_margin_change_percentage_points": margin_change,
        },
        "current_period": performance_report.get("current_period"),
        "comparison_period": performance_report.get("comparison_period"),
        "financial_record_count": len(financial_records),
        "scoring_method": (
            "30% revenue growth + 40% PAT growth + "
            "30% net profit margin movement"
        ),
    }


def calculate_strategic_score(strategic_reports):
    if not strategic_reports:
        return None, {
            "status": "insufficient_data",
            "reason": "No accepted Strategic Change Tracker reports found."
        }

    # Use the latest accepted comparison, not historical experimental runs.
    def report_order(report):
        created_at = report.get("created_at")
        # MongoDB may return timezone-aware datetimes while older records
        # or test fixtures may contain naive values. ISO strings provide a
        # stable, comparable tie-breaker without mixing datetime types.
        created_text = (
            created_at.isoformat()
            if isinstance(created_at, datetime)
            else str(created_at or "")
        )
        return (str(report.get("current_period", "")), created_text)

    latest = max(strategic_reports, key=report_order)

    findings = latest.get("findings", [])
    category_results = []
    supported_scores = []

    for category in STRATEGIC_CATEGORIES:
        finding = next(
            (
                item for item in findings
                if item.get("category") == category
            ),
            None
        )

        if not finding:
            category_results.append({
                "category": category,
                "status": "not_assessed",
            })
            continue

        evidence = finding.get("current_evidence", [])
        strengths = [
            STRENGTH_VALUES.get(
                item.get("evidence_strength", "").lower()
            )
            for item in evidence
            if item.get("evidence_strength", "").lower()
            in STRENGTH_VALUES
        ]

        if strengths:
            category_score = round(
                sum(strengths) / len(strengths), 2
            )
            supported_scores.append(category_score)

            category_results.append({
                "category": category,
                "status": "evidence_detected",
                "classification": finding.get("classification"),
                "evidence_count": len(evidence),
                "average_evidence_strength": category_score,
            })
        else:
            category_results.append({
                "category": category,
                "status": "no_qualifying_current_evidence",
                "classification": finding.get("classification"),
                "evidence_count": len(evidence),
            })

    if not supported_scores:
        return None, {
            "status": "insufficient_data",
            "reason": "No qualifying current strategic evidence found."
        }

    score = round(
        sum(supported_scores) / len(supported_scores), 2
    )

    return score, {
        "status": "available",
        "score": score,
        "supported_categories": len(supported_scores),
        "total_categories_assessed": len(STRATEGIC_CATEGORIES),
        "category_results": category_results,
        "comparison_period": latest.get("comparison_period"),
        "analysis_version": latest.get("analysis_version"),
        "source_report_id": str(latest.get("_id")),
        "scoring_note": (
            "Average evidence-strength indicator across categories "
            "with qualifying current evidence. It does not establish "
            "that a strategic initiative is successful."
        ),
    }


def calculate_risk_score(anomaly_report):
    if not anomaly_report:
        return None, {
            "status": "insufficient_data",
            "reason": "Financial anomaly report missing."
        }

    findings = anomaly_report.get("findings", [])

    penalties = {
        "HIGH": 50,
        "MEDIUM": 30,
        "WATCHLIST": 15,
    }

    total_penalty = 0
    risk_findings = []

    for finding in findings:
        severity = str(
            finding.get("severity", "")
        ).upper()

        penalty = penalties.get(severity, 0)
        total_penalty += penalty

        if penalty:
            risk_findings.append({
                "finding_id": finding.get("finding_id"),
                "title": finding.get("title"),
                "severity": severity,
                "status": finding.get("status"),
                "penalty": penalty,
                "interpretation": finding.get("interpretation"),
                "evidence": finding.get("evidence", []),
            })

    score = round(clamp(100 - total_penalty), 2)

    return score, {
        "status": "available",
        "score": score,
        "risk_findings": risk_findings,
        "total_findings": len(findings),
        "negative_findings": len(risk_findings),
        "positive_divergences": sum(
            1 for item in findings
            if str(item.get("severity", "")).upper() == "POSITIVE"
        ),
        "scoring_note": (
            "100 minus severity penalties. Positive divergences "
            "are disclosed separately and do not reduce risk."
        ),
    }


def calculate_evidence_quality(
    financial_records,
    strategic_reports,
    anomaly_report
):
    if not financial_records:
        return None, {
            "status": "insufficient_data",
            "reason": "No validated financial records available."
        }

    # Financial completeness: 12 expected metrics for each of 2 periods.
    expected_financial_records = 24

    valid_financial_records = [
        record for record in financial_records
        if record.get("validation_status") == "validated"
        and record.get("document_url")
        and record.get("document_sha256")
        and record.get("source_excerpt")
        and record.get("page_number") is not None
    ]

    financial_completeness = min(
        100,
        len(valid_financial_records)
        / expected_financial_records * 100
    )

    strategic_items = []

    for report in strategic_reports:
        for finding in report.get("findings", []):
            for evidence in (
                finding.get("current_evidence", [])
                + finding.get("previous_evidence", [])
            ):
                strategic_items.append(evidence)

    traceable_strategic_items = [
        item for item in strategic_items
        if item.get("document_url")
        and item.get("document_sha256")
        and item.get("pdf_page_number") is not None
        and item.get("source_excerpts")
    ]

    if strategic_items:
        strategic_traceability = (
            len(traceable_strategic_items)
            / len(strategic_items) * 100
        )
    else:
        strategic_traceability = 0

    anomaly_evidence = []

    if anomaly_report:
        for finding in anomaly_report.get("findings", []):
            anomaly_evidence.extend(finding.get("evidence", []))

    if anomaly_evidence:
        traceable_anomaly_evidence = [
            item for item in anomaly_evidence
            if item.get("source_url")
            and item.get("document_sha256")
            and item.get("pdf_page_index") is not None
            and item.get("source_excerpt")
        ]

        anomaly_traceability = (
            len(traceable_anomaly_evidence)
            / len(anomaly_evidence) * 100
        )
    else:
        # No anomaly evidence is not proof of complete coverage.
        anomaly_traceability = None

    scores = [
        financial_completeness,
        strategic_traceability,
    ]

    if anomaly_traceability is not None:
        scores.append(anomaly_traceability)

    score = round(sum(scores) / len(scores), 2)

    return score, {
        "status": "available",
        "score": score,
        "financial_completeness_pct": round(
            financial_completeness, 2
        ),
        "financial_records_validated": len(valid_financial_records),
        "financial_records_expected": expected_financial_records,
        "strategic_evidence_traceability_pct": round(
            strategic_traceability, 2
        ),
        "strategic_evidence_records": len(strategic_items),
        "traceable_strategic_evidence_records": len(
            traceable_strategic_items
        ),
        "anomaly_evidence_traceability_pct": (
            round(anomaly_traceability, 2)
            if anomaly_traceability is not None else None
        ),
        "anomaly_evidence_records": len(anomaly_evidence),
    }


def build_company_scorecard(
    company,
    financial_records,
    performance_report,
    strategic_reports,
    anomaly_report
):
    symbol = company.get("symbol")

    if not financial_records:
        return {
            "company_symbol": symbol,
            "company_name": company.get("company_name")
            or company.get("name"),
            "status": "insufficient_data",
            "overall_score": None,
            "components": {},
            "limitations": [
                "No validated financial records are available.",
                "The company has not yet completed the required "
                "intelligence-processing pipeline.",
            ],
        }

    financial_score, financial_details = calculate_financial_score(
        performance_report,
        financial_records
    )

    strategic_score, strategic_details = calculate_strategic_score(
        strategic_reports
    )

    risk_score, risk_details = calculate_risk_score(anomaly_report)

    evidence_score, evidence_details = calculate_evidence_quality(
        financial_records,
        strategic_reports,
        anomaly_report
    )

    components = {
        "financial_performance": {
            "weight": WEIGHTS["financial_performance"],
            "score": financial_score,
            "details": financial_details,
        },
        "strategic_signals": {
            "weight": WEIGHTS["strategic_signals"],
            "score": strategic_score,
            "details": strategic_details,
        },
        "risk_signals": {
            "weight": WEIGHTS["risk_signals"],
            "score": risk_score,
            "details": risk_details,
        },
        "evidence_quality": {
            "weight": WEIGHTS["evidence_quality"],
            "score": evidence_score,
            "details": evidence_details,
        },
    }

    available_components = [
        component["score"]
        for component in components.values()
        if component["score"] is not None
    ]

    # Do not publish a partial weighted score as if it were complete.
    all_components_available = all(
        component["score"] is not None
        for component in components.values()
    )

    if all_components_available:
        overall_score = round(
            sum(
                components[name]["score"] * WEIGHTS[name]
                for name in WEIGHTS
            ),
            2
        )
        status = "scored"
    else:
        overall_score = None
        status = "partial_data"

    return {
        "company_symbol": symbol,
        "company_name": company.get("company_name")
        or company.get("name"),
        "status": status,
        "overall_score": overall_score,
        "available_components": len(available_components),
        "total_components": len(WEIGHTS),
        "components": components,
        "weights": WEIGHTS,
        "source_coverage": {
            "validated_financial_records": len(financial_records),
            "financial_performance_report_available": (
                performance_report is not None
            ),
            "accepted_strategic_reports": len(strategic_reports),
            "anomaly_report_available": anomaly_report is not None,
        },
        "limitations": [
            "Scores are deterministic research indicators, not "
            "investment recommendations.",
            "Strategic evidence may contain false positives or omissions.",
            "Only processed and validated evidence is considered.",
            "The score is not calibrated against historical company outcomes.",
        ],
    }


def generate_company_intelligence_scorecard(db=None, persist=True):
    """Build all 57 cohort rows, optionally persisting the report.

    Passing a database handle with persist=False is safe for dashboard reads.
    """
    client = None
    if db is None:
        client, db = connect_to_mongodb()

    try:
        print("\n========== COMPANY INTELLIGENCE SCORECARD ==========")

        companies = get_project_companies(db)
        project_symbols = [item["symbol"] for item in companies if item.get("symbol")]
        print("Registered companies:", len(companies))

        financial_records = list(
            db["financial_data"].find({
                "validation_status": "validated",
                "consolidation": "consolidated",
                "superseded_at": {"$exists": False},
                "company_symbol": {"$in": project_symbols},
            })
        )

        # Load the latest available report per company. The previous
        # implementation fetched only RELIANCE and therefore produced
        # misleadingly incomplete NIFTY 100 scorecards.
        performance_reports = list(
            db["intelligence_reports"].find({
                "analysis_type": "financial_performance",
                "analysis_version": "2.0.0",
                "scope": PROJECT_SCOPE_ID,
                "report_status": "generated",
                "company_symbol": {"$in": project_symbols},
            }).sort("generated_at", -1)
        )

        anomaly_reports = list(
            db["intelligence_reports"].find({
                "report_type": "financial_anomaly_detection",
                "analysis_version": "2.0.0",
                "scope": PROJECT_SCOPE_ID,
                "report_status": "completed",
                "company_symbol": {"$in": project_symbols},
            }).sort("generated_at", -1)
        )

        strategic_reports = list(
            db["intelligence_reports"].find({
                "report_type": "strategic_change_tracker",
                "report_status": "completed",
                "analysis_version": "1.4.0",
                "scope": PROJECT_SCOPE_ID,
                "company_symbol": {"$in": project_symbols},
            })
        )

        performance_by_company = {}
        for item in performance_reports:
            symbol = item.get("company_symbol")
            if symbol:
                performance_by_company.setdefault(symbol, item)

        anomaly_by_company = {}
        for item in anomaly_reports:
            symbol = item.get("company_symbol")
            if symbol:
                anomaly_by_company.setdefault(symbol, item)

        strategic_by_company = {}
        for item in strategic_reports:
            symbol = item.get("company_symbol")
            if symbol:
                strategic_by_company.setdefault(symbol, []).append(item)

        financial_by_company = {}
        for item in financial_records:
            symbol = item.get("company_symbol")
            if symbol:
                financial_by_company.setdefault(symbol, []).append(item)

        scorecards = []

        for company in companies:
            symbol = company.get("symbol")

            company_financial = financial_by_company.get(symbol, [])
            company_performance = performance_by_company.get(symbol)
            company_anomaly = anomaly_by_company.get(symbol)
            company_strategic = strategic_by_company.get(symbol, [])

            scorecard = build_company_scorecard(
                company,
                company_financial,
                company_performance,
                company_strategic,
                company_anomaly,
            )

            scorecards.append(scorecard)

        scored = [
            item for item in scorecards
            if item["status"] == "scored"
        ]

        insufficient = [
            item for item in scorecards
            if item["status"] == "insufficient_data"
        ]

        partial = [
            item for item in scorecards
            if item["status"] == "partial_data"
        ]

        report = {
            "report_type": REPORT_TYPE,
            "analysis_version": ANALYSIS_VERSION,
            "scope": PROJECT_SCOPE_ID,
            "report_status": "completed",
            "generated_at": datetime.now(timezone.utc),
            "summary": {
                "registered_companies": len(companies),
                "scored_companies": len(scored),
                "partial_data_companies": len(partial),
                "insufficient_data_companies": len(insufficient),
                "average_score": (
                    round(
                        sum(item["overall_score"] for item in scored)
                        / len(scored),
                        2
                    )
                    if scored else None
                ),
            },
            "scoring_weights": WEIGHTS,
            "scorecards": scorecards,
            "methodology": {
                "financial_performance": (
                    "Revenue growth 30%, PAT growth 40%, "
                    "net margin movement 30%."
                ),
                "strategic_signals": (
                    "Average evidence-strength indicator across "
                    "categories with qualifying current evidence."
                ),
                "risk_signals": (
                    "100 minus severity penalties: HIGH 50, "
                    "MEDIUM 30, WATCHLIST 15."
                ),
                "evidence_quality": (
                    "Average of financial completeness, strategic "
                    "traceability and available anomaly traceability."
                ),
                "overall_score": (
                    "Weighted sum; published only when all four "
                    "components are available."
                ),
            },
            "project_scope": {
                "registered_company_count": len(companies),
                "company_symbols": project_symbols,
            },
            "limitations": [
                "The scorecard covers the defined 57-company project cohort, not the full NIFTY 100 registry.",
                "Only companies with sufficient source data receive scores.",
                "Insufficient data is not equivalent to poor performance.",
                "Strategic evidence is heuristic and requires human review.",
                "Scoring thresholds are prototype rules, not calibrated models.",
            ],
        }

        # One current 57-company scorecard report per analysis version.
        if persist:
            db["intelligence_reports"].replace_one(
                {
                    "report_type": REPORT_TYPE,
                    "analysis_version": ANALYSIS_VERSION,
                    "scope": PROJECT_SCOPE_ID,
                },
                report,
                upsert=True,
            )

        print("\nSCORECARD SUMMARY")
        print("Scored companies:", len(scored))
        print("Partial data:", len(partial))
        print("Insufficient data:", len(insufficient))

        print("\nCOMPANY RESULTS")

        for item in scorecards:
            print(
                item["company_symbol"],
                "| Status:", item["status"],
                "| Overall score:", item["overall_score"],
            )

        print("\nReport persisted successfully." if persist else "\nRead-only report built successfully.")
        print("Report type:", REPORT_TYPE)
        print("Analysis version:", ANALYSIS_VERSION)
        print("\n========== SCORECARD COMPLETED ==========")
        return report

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    generate_company_intelligence_scorecard()
