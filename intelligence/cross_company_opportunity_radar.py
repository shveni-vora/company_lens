
from collections import defaultdict
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_companies


ANALYSIS_VERSION = "1.1.0"
MIN_COMPANIES_FOR_OPPORTUNITY = 2

CATEGORY_LABELS = {
    "business_expansion": "Business Expansion",
    "capital_allocation": "Capital Allocation",
    "strategic_priorities": "Strategic Priorities",
    "technology_innovation": "Technology and Innovation",
    "partnerships_acquisitions": "Partnerships and Acquisitions",
    "sustainability": "Sustainability",
    "management_outlook": "Management Outlook",
}


def extract_report_evidence(report):
    """
    Extract traceable evidence from a Strategic Change Tracker report.

    Evidence remains a candidate because the source tracker uses
    keyword/context-based detection and requires human review.
    """

    extracted = []

    for finding in report.get("findings", []):
        category = finding.get("category", "uncategorized")

        for period_type in ("previous_evidence", "current_evidence"):
            evidence_items = finding.get(period_type, [])

            for item in evidence_items:
                raw_excerpts = item.get("source_excerpts", [])
                if isinstance(raw_excerpts, str):
                    raw_excerpts = [raw_excerpts]
                if not isinstance(raw_excerpts, list):
                    raw_excerpts = []
                excerpts = [
                    str(value).strip()
                    for value in raw_excerpts
                    if isinstance(value, str) and value.strip()
                ]
                document_url = item.get("document_url")
                document_hash = item.get("document_sha256")
                page_number = item.get("pdf_page_number")
                company_symbol = (
                    item.get("company_symbol")
                    or report.get("company_symbol")
                )

                # Radar themes require traceable source passages, not just
                # category labels or metadata without a page-level citation.
                if not (
                    company_symbol
                    and company_symbol == report.get("company_symbol")
                    and document_url
                    and document_hash
                    and page_number is not None
                    and excerpts
                ):
                    continue

                for excerpt in excerpts:
                    extracted.append({
                        "company_symbol": company_symbol,
                        "category": category,
                        "period": (
                            report.get("previous_period")
                            if period_type == "previous_evidence"
                            else report.get("current_period")
                        ),
                        "evidence_period_type": period_type,
                        "document_url": document_url,
                        "document_sha256": document_hash,
                        "pdf_page_number": page_number,
                        "page_number_convention": item.get(
                            "page_number_convention"
                        ),
                        "matched_terms": item.get("matched_terms", []),
                        "source_excerpt": excerpt,
                        "source_analysis_version": report.get(
                            "analysis_version"
                        ),
                        "source_report_id": str(report.get("_id")),
                        "review_required": finding.get(
                            "review_required", True
                        ),
                        "source_classification": finding.get(
                            "classification"
                        ),
                    })

    return extracted


def deduplicate_evidence(evidence_items):
    """Remove repeated evidence using document, page and excerpt identity."""

    unique = {}

    for item in evidence_items:
        key = (
            item.get("company_symbol"),
            item.get("category"),
            item.get("document_sha256"),
            item.get("pdf_page_number"),
            item.get("source_excerpt"),
        )

        unique[key] = item

    return list(unique.values())


def calculate_opportunity_score(company_count, evidence_count, period_count):
    """
    Calculate a transparent heuristic score.

    This is a prioritisation score, not a probability or confidence score.
    """

    score = (
        min(company_count, 10) * 10
        + min(evidence_count, 20) * 2
        + min(period_count, 5) * 4
    )

    return min(score, 100)


def build_radar_opportunities(evidence_items):
    """Group evidence by strategic theme and calculate coverage."""

    grouped = defaultdict(list)

    for evidence in evidence_items:
        category = evidence.get("category", "uncategorized")

        if (
            evidence.get("company_symbol")
            and evidence.get("document_url")
            and evidence.get("document_sha256")
            and evidence.get("pdf_page_number") is not None
            and isinstance(evidence.get("source_excerpt"), str)
            and evidence["source_excerpt"].strip()
        ):
            grouped[category].append(evidence)

    opportunities = []

    for category, category_evidence in grouped.items():
        category_evidence = deduplicate_evidence(category_evidence)

        companies = sorted({
            item["company_symbol"]
            for item in category_evidence
            if item.get("company_symbol")
        })

        periods = sorted({
            item["period"]
            for item in category_evidence
            if item.get("period")
        })

        company_count = len(companies)
        evidence_count = len(category_evidence)

        if company_count >= MIN_COMPANIES_FOR_OPPORTUNITY:
            coverage_status = "multi_company_candidate"
        else:
            coverage_status = "insufficient_company_coverage"

        score = (
            calculate_opportunity_score(
                company_count,
                evidence_count,
                len(periods)
            )
            if company_count >= MIN_COMPANIES_FOR_OPPORTUNITY
            else None
        )

        opportunities.append({
            "category": category,
            "theme": CATEGORY_LABELS.get(
                category,
                category.replace("_", " ").title()
            ),
            "coverage_status": coverage_status,
            "companies": companies,
            "company_count": company_count,
            "evidence_count": evidence_count,
            "periods_observed": periods,
            "period_count": len(periods),
            "priority_score": score,
            "score_type": "heuristic_prioritisation_not_probability",
            "evidence_status": "candidate_requires_human_review",
            "evidence": category_evidence,
            "interpretation": (
                "Evidence appears across multiple companies. "
                "Review source passages before treating this as "
                "a confirmed industry opportunity."
                if company_count >= MIN_COMPANIES_FOR_OPPORTUNITY
                else
                "This theme has evidence from fewer than two companies. "
                "It cannot yet be considered a cross-company opportunity."
            ),
        })

    opportunities.sort(
        key=lambda item: (
            item["company_count"],
            item["priority_score"],
            item["evidence_count"]
        ),
        reverse=True
    )

    return opportunities


def generate_cross_company_radar(db=None, persist=True):
    """Build the 57-company radar, optionally persisting the result.

    Passing an existing database handle allows the dashboard to render the
    report in read-only mode when MongoDB writes are unavailable.
    """
    client = None
    if db is None:
        client, db = connect_to_mongodb()

    try:
        print("\n========== CROSS-COMPANY OPPORTUNITY RADAR ==========")

        # Registered universe
        project_companies = get_project_companies(db)
        project_symbols = [item["symbol"] for item in project_companies if item.get("symbol")]
        registered_companies = len(project_symbols)

        # Load completed Strategic Change Tracker reports.
        reports = list(
            db["intelligence_reports"].find({
                "report_type": "strategic_change_tracker",
                "report_status": "completed",
                "analysis_version": "1.3.0",
                "scope": PROJECT_SCOPE_ID,
                "company_symbol": {"$in": project_symbols},
            })
        )

        if not reports:
            print("No completed Strategic Change Tracker reports found; generating an empty-coverage report for the project cohort.")

        print("Registered companies:", registered_companies)
        print("Strategic reports loaded:", len(reports))

        # Extract and consolidate candidate evidence.
        all_evidence = []

        for report in reports:
            all_evidence.extend(extract_report_evidence(report))

        all_evidence = deduplicate_evidence(all_evidence)

        opportunities = build_radar_opportunities(all_evidence)

        participating_companies = sorted({
            item["company_symbol"]
            for item in all_evidence
            if item.get("company_symbol")
        })

        cross_company_themes = [
            item for item in opportunities
            if item["coverage_status"] == "multi_company_candidate"
        ]

        if len(participating_companies) < MIN_COMPANIES_FOR_OPPORTUNITY:
            overall_status = "insufficient_company_coverage"
        elif cross_company_themes:
            overall_status = "cross_company_candidates_detected"
        else:
            overall_status = "no_cross_company_themes_detected"

        generated_at = datetime.now(timezone.utc)

        report_document = {
            "report_type": "cross_company_opportunity_radar",
            "analysis_version": ANALYSIS_VERSION,
            "analysis_method": "strategic_evidence_aggregation",
            "scope": PROJECT_SCOPE_ID,
            "project_scope": {
                "registered_company_count": registered_companies,
                "company_symbols": project_symbols,
            },
            "generated_at": generated_at,
            "report_status": "completed",
            "overall_status": overall_status,
            "coverage": {
                "registered_company_count": registered_companies,
                "registered_companies": registered_companies,
                "participating_company_count": len(
                    participating_companies
                ),
                "participating_companies": participating_companies,
                "source_report_count": len(reports),
                "unique_evidence_count": len(all_evidence),
                "opportunity_theme_count": len(opportunities),
                "cross_company_theme_count": len(cross_company_themes),
                "minimum_companies_required": (
                    MIN_COMPANIES_FOR_OPPORTUNITY
                ),
            },
            "summary": {
                "themes": len(opportunities),
                "cross_company_candidates": len(cross_company_themes),
                "insufficient_coverage_themes": sum(
                    1 for item in opportunities
                    if item["coverage_status"]
                    == "insufficient_company_coverage"
                ),
            },
            "opportunities": opportunities,
            "limitations": [
                "Strategic themes originate from candidate evidence "
                "in Strategic Change Tracker reports.",
                "Keyword and contextual matching does not establish "
                "a confirmed strategic opportunity.",
                "A theme requires evidence from at least two distinct "
                "companies to qualify as a cross-company candidate.",
                "Priority scores are heuristic and are not probabilities.",
                "The registered-company denominator is the 57-company project cohort; only companies represented in source reports can contribute evidence.",
                "Human review is required before business conclusions "
                "are drawn.",
            ],
        }

        # Persist one current report per analysis version so repeated
        # batch ingestion runs remain idempotent.
        result = None
        if persist:
            result = db["intelligence_reports"].replace_one(
                {
                    "report_type": "cross_company_opportunity_radar",
                    "analysis_version": ANALYSIS_VERSION,
                    "scope": PROJECT_SCOPE_ID,
                },
                report_document,
                upsert=True,
            )

        print("\nOverall status:", overall_status)
        print("Participating companies:", len(participating_companies))
        print("Unique evidence records:", len(all_evidence))
        print("Themes identified:", len(opportunities))
        print("Cross-company candidates:", len(cross_company_themes))

        print("\nTHEME BREAKDOWN")

        for opportunity in opportunities:
            print("\nTheme:", opportunity["theme"])
            print("Companies:", opportunity["company_count"])
            print("Evidence records:", opportunity["evidence_count"])
            print("Priority score:", opportunity["priority_score"])
            print("Coverage:", opportunity["coverage_status"])

        print("\nReport persisted successfully." if persist else "\nRead-only report built successfully.")
        print(
            "MongoDB report ID:",
            (result.upserted_id or "updated existing report")
            if result is not None else "read-only preview",
        )
        print("\n========== RADAR COMPLETED ==========")
        return report_document

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    generate_cross_company_radar()
