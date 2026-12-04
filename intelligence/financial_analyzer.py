
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb


# ============================================================
# CONFIGURATION
# ============================================================

COMPANY_SYMBOL = "RELIANCE"

FILING_TITLE = "Annual Report for the year 2025-2026"

DOCUMENT_PAGE = 100

CONSOLIDATION = "consolidated"

CURRENT_PERIOD = "2025-26"
PREVIOUS_PERIOD = "2024-25"

ANALYSIS_TYPE = "financial_performance"

ANALYSIS_VERSION = "1.0"

REQUIRED_METRICS = [
    "revenue_from_operations",
    "other_income",
    "total_income",
    "total_expenses",
    "profit_before_share_of_associates_and_tax",
    "profit_after_tax",
    "share_of_profit_of_associates_and_jvs",
    "profit_for_the_year",
    "profit_attributable_to_owners",
    "profit_attributable_to_nci",
    "basic_eps",
    "diluted_eps",
]


# ============================================================
# BASIC CALCULATION UTILITIES
# ============================================================

def percentage_change(current, previous):
    """
    Calculate percentage change between two financial periods.

    Returns None if the previous value is zero or unavailable.
    """

    if previous is None or current is None:
        return None

    if previous == 0:
        return None

    return round(
        ((current - previous) / abs(previous)) * 100,
        2,
    )


def calculate_margin(profit, revenue):
    """Calculate profit as a percentage of revenue."""

    if revenue is None or revenue == 0:
        return None

    return round(
        (profit / revenue) * 100,
        2,
    )


def format_percentage(value):
    """Format percentage values for readable reports."""

    if value is None:
        return "Not available"

    return f"{value:+.2f}%"


# ============================================================
# LOAD VALIDATED FINANCIAL DATA
# ============================================================

def load_validated_financial_data(
    db,
    document_sha256,
    period,
):
    """
    Load only validated financial records.

    The data must belong to:
    - Reliance
    - The selected annual report
    - The specified financial year
    - Consolidated financial statements
    - The verified statement page
    """

    query = {
        "company_symbol": COMPANY_SYMBOL,
        "document_sha256": document_sha256,
        "page_number": DOCUMENT_PAGE,
        "period_label": period,
        "consolidation": CONSOLIDATION,
        "validation_status": "validated",
        "extraction_method": "pymupdf_coordinate_rows",
    }

    records = list(
        db.financial_data.find(query)
    )

    metrics = {}

    for record in records:

        metric = record.get("metric")

        if metric in metrics:

            raise ValueError(
                f"Duplicate financial metric found: {metric}"
            )

        metrics[metric] = record

    missing_metrics = [
        metric
        for metric in REQUIRED_METRICS
        if metric not in metrics
    ]

    if missing_metrics:

        raise ValueError(
            f"Missing validated metrics for {period}: "
            f"{missing_metrics}"
        )

    return metrics


# ============================================================
# EXTRACT FINANCIAL VALUES
# ============================================================

def get_metric_value(records, metric):
    """Return a numeric value from a financial record."""

    record = records.get(metric)

    if not record:
        raise ValueError(
            f"Missing metric: {metric}"
        )

    value = record.get("metric_value")

    if not isinstance(value, (int, float)):
        raise ValueError(
            f"Invalid numeric value for {metric}: {value}"
        )

    return value


def build_period_values(records):
    """Create a clean dictionary of financial values."""

    return {
        metric: get_metric_value(records, metric)
        for metric in REQUIRED_METRICS
    }


# ============================================================
# GROWTH ANALYSIS
# ============================================================

def calculate_growth_analysis(
    current_values,
    previous_values,
):
    """Calculate year-over-year growth for key metrics."""

    growth_metrics = [
        "revenue_from_operations",
        "other_income",
        "total_income",
        "total_expenses",
        "profit_before_share_of_associates_and_tax",
        "profit_after_tax",
        "profit_for_the_year",
        "profit_attributable_to_owners",
        "profit_attributable_to_nci",
        "basic_eps",
        "diluted_eps",
    ]

    results = {}

    for metric in growth_metrics:

        current = current_values[metric]
        previous = previous_values[metric]

        results[metric] = {
            "current_period_value": current,
            "previous_period_value": previous,
            "absolute_change": round(
                current - previous,
                2,
            ),
            "percentage_change": percentage_change(
                current,
                previous,
            ),
        }

    return results


# ============================================================
# PROFITABILITY ANALYSIS
# ============================================================

def calculate_profitability_analysis(
    current_values,
    previous_values,
):
    """Calculate profitability indicators for both years."""

    current_revenue = current_values[
        "revenue_from_operations"
    ]

    previous_revenue = previous_values[
        "revenue_from_operations"
    ]

    profitability = {
        "net_profit_margin": {
            "current_period": calculate_margin(
                current_values["profit_after_tax"],
                current_revenue,
            ),
            "previous_period": calculate_margin(
                previous_values["profit_after_tax"],
                previous_revenue,
            ),
        },

        "profit_before_tax_margin": {
            "current_period": calculate_margin(
                current_values[
                    "profit_before_share_of_associates_and_tax"
                ],
                current_revenue,
            ),
            "previous_period": calculate_margin(
                previous_values[
                    "profit_before_share_of_associates_and_tax"
                ],
                previous_revenue,
            ),
        },

        "profit_for_the_year_margin": {
            "current_period": calculate_margin(
                current_values["profit_for_the_year"],
                current_revenue,
            ),
            "previous_period": calculate_margin(
                previous_values["profit_for_the_year"],
                previous_revenue,
            ),
        },

        "expense_to_revenue_ratio": {
            "current_period": calculate_margin(
                current_values["total_expenses"],
                current_revenue,
            ),
            "previous_period": calculate_margin(
                previous_values["total_expenses"],
                previous_revenue,
            ),
        },
    }

    # Calculate percentage-point changes.
    for metric_data in profitability.values():

        current = metric_data["current_period"]
        previous = metric_data["previous_period"]

        metric_data["percentage_point_change"] = round(
            current - previous,
            2,
        )

    return profitability


# ============================================================
# DETERMINISTIC BUSINESS INSIGHTS
# ============================================================

def generate_insights(
    growth,
    profitability,
):
    """
    Generate descriptive insights using deterministic rules.

    These are financial observations, not investment advice.
    """

    insights = []

    revenue_growth = growth[
        "revenue_from_operations"
    ]["percentage_change"]

    pat_growth = growth[
        "profit_after_tax"
    ]["percentage_change"]

    owners_growth = growth[
        "profit_attributable_to_owners"
    ]["percentage_change"]

    expense_growth = growth[
        "total_expenses"
    ]["percentage_change"]

    eps_growth = growth[
        "basic_eps"
    ]["percentage_change"]

    net_margin_change = profitability[
        "net_profit_margin"
    ]["percentage_point_change"]

    expense_ratio_change = profitability[
        "expense_to_revenue_ratio"
    ]["percentage_point_change"]

    # --------------------------------------------------------
    # Revenue performance
    # --------------------------------------------------------

    if revenue_growth is not None:

        if revenue_growth > 0:

            insights.append({
                "category": "revenue",
                "title": "Revenue increased",
                "observation": (
                    f"Revenue from operations increased by "
                    f"{revenue_growth:.2f}% year over year."
                ),
                "direction": "positive",
            })

        elif revenue_growth < 0:

            insights.append({
                "category": "revenue",
                "title": "Revenue declined",
                "observation": (
                    f"Revenue from operations declined by "
                    f"{abs(revenue_growth):.2f}% year over year."
                ),
                "direction": "negative",
            })

        else:

            insights.append({
                "category": "revenue",
                "title": "Revenue remained unchanged",
                "observation": (
                    "Revenue from operations remained unchanged."
                ),
                "direction": "neutral",
            })

    # --------------------------------------------------------
    # Profit growth versus revenue growth
    # --------------------------------------------------------

    if (
        revenue_growth is not None
        and pat_growth is not None
    ):

        if pat_growth > revenue_growth:

            insights.append({
                "category": "profitability",
                "title": "Profit grew faster than revenue",
                "observation": (
                    f"Profit after tax grew by {pat_growth:.2f}%, "
                    f"compared with revenue growth of "
                    f"{revenue_growth:.2f}%."
                ),
                "direction": "positive",
            })

        elif pat_growth < revenue_growth:

            insights.append({
                "category": "profitability",
                "title": "Profit growth trailed revenue growth",
                "observation": (
                    f"Profit after tax grew by {pat_growth:.2f}%, "
                    f"below revenue growth of "
                    f"{revenue_growth:.2f}%."
                ),
                "direction": "neutral",
            })

    # --------------------------------------------------------
    # Net profit margin
    # --------------------------------------------------------

    if net_margin_change > 0:

        insights.append({
            "category": "margins",
            "title": "Net profit margin improved",
            "observation": (
                f"Net profit margin increased by "
                f"{net_margin_change:.2f} percentage points."
            ),
            "direction": "positive",
        })

    elif net_margin_change < 0:

        insights.append({
            "category": "margins",
            "title": "Net profit margin declined",
            "observation": (
                f"Net profit margin decreased by "
                f"{abs(net_margin_change):.2f} percentage points."
            ),
            "direction": "negative",
        })

    # --------------------------------------------------------
    # Expense growth
    # --------------------------------------------------------

    if (
        expense_growth is not None
        and revenue_growth is not None
    ):

        if expense_growth > revenue_growth:

            insights.append({
                "category": "expenses",
                "title": "Expenses grew faster than revenue",
                "observation": (
                    f"Total expenses grew by {expense_growth:.2f}%, "
                    f"compared with revenue growth of "
                    f"{revenue_growth:.2f}%."
                ),
                "direction": "negative",
            })

        else:

            insights.append({
                "category": "expenses",
                "title": "Expense growth remained below revenue growth",
                "observation": (
                    f"Total expenses grew by {expense_growth:.2f}%, "
                    f"below revenue growth of "
                    f"{revenue_growth:.2f}%."
                ),
                "direction": "positive",
            })

    # --------------------------------------------------------
    # Expense-to-revenue ratio
    # --------------------------------------------------------

    if expense_ratio_change < 0:

        insights.append({
            "category": "expenses",
            "title": "Expense ratio improved",
            "observation": (
                f"Total expenses as a percentage of revenue "
                f"decreased by {abs(expense_ratio_change):.2f} "
                f"percentage points."
            ),
            "direction": "positive",
        })

    elif expense_ratio_change > 0:

        insights.append({
            "category": "expenses",
            "title": "Expense ratio increased",
            "observation": (
                f"Total expenses as a percentage of revenue "
                f"increased by {expense_ratio_change:.2f} "
                f"percentage points."
            ),
            "direction": "negative",
        })

    # --------------------------------------------------------
    # Owners' profit
    # --------------------------------------------------------

    if owners_growth is not None:

        insights.append({
            "category": "shareholder_earnings",
            "title": "Owners' profit growth",
            "observation": (
                f"Profit attributable to owners changed by "
                f"{owners_growth:+.2f}% year over year."
            ),
            "direction": (
                "positive"
                if owners_growth > 0
                else "negative"
                if owners_growth < 0
                else "neutral"
            ),
        })

    # --------------------------------------------------------
    # EPS
    # --------------------------------------------------------

    if eps_growth is not None:

        insights.append({
            "category": "earnings_per_share",
            "title": "Basic EPS performance",
            "observation": (
                f"Basic earnings per share changed by "
                f"{eps_growth:+.2f}% year over year."
            ),
            "direction": (
                "positive"
                if eps_growth > 0
                else "negative"
                if eps_growth < 0
                else "neutral"
            ),
        })

    return insights


# ============================================================
# SOURCE REFERENCES
# ============================================================


def build_source_references(
    current_records,
    previous_records,
):
    """
    Group source references by financial year and printed page.

    This preserves both printed pages 198 and 199 and
    associates each page with the metrics extracted from it.
    """

    references = []

    for period, records in [
        (CURRENT_PERIOD, current_records),
        (PREVIOUS_PERIOD, previous_records),
    ]:

        grouped_sources = {}

        for metric, record in records.items():

            key = (
                record.get("document_sha256"),
                record.get("page_number"),
                record.get("printed_page_number"),
                record.get("document_url"),
            )

            if key not in grouped_sources:

                grouped_sources[key] = {
                    "period": period,
                    "source_type": "annual_report",
                    "document_title": record.get(
                        "document_title"
                    ),
                    "source_url": record.get(
                        "document_url"
                    ),
                    "document_sha256": record.get(
                        "document_sha256"
                    ),
                    "pdf_page_index": record.get(
                        "page_number"
                    ),
                    "printed_page_number": record.get(
                        "printed_page_number"
                    ),
                    "consolidation": record.get(
                        "consolidation"
                    ),
                    "validation_status": record.get(
                        "validation_status"
                    ),
                    "supporting_metrics": [],
                }

            grouped_sources[key][
                "supporting_metrics"
            ].append(metric)

        references.extend(
            grouped_sources.values()
        )

    return references


# ============================================================
# BUILD FINANCIAL ANALYSIS REPORT
# ============================================================

def build_analysis_report(
    current_records,
    previous_records,
    current_values,
    previous_values,
):
    """Combine growth, profitability and business insights."""

    growth = calculate_growth_analysis(
        current_values,
        previous_values,
    )

    profitability = calculate_profitability_analysis(
        current_values,
        previous_values,
    )

    insights = generate_insights(
        growth,
        profitability,
    )

    sources = build_source_references(
        current_records,
        previous_records,
    )

    return {
        "company_symbol": COMPANY_SYMBOL,
        "analysis_type": ANALYSIS_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "analysis_period": {
            "current_period": CURRENT_PERIOD,
            "comparison_period": PREVIOUS_PERIOD,
        },
        "consolidation": CONSOLIDATION,
        "currency": "INR",
        "value_unit": "INR crore",
        "growth_analysis": growth,
        "profitability_analysis": profitability,
        "business_insights": insights,
        "source_references": sources,
        "input_validation_status": "validated",
        "analysis_method": "deterministic_financial_analysis",
        "generated_at": datetime.now(timezone.utc),
    }


# ============================================================
# SAVE REPORT TO MONGODB
# ============================================================

def save_analysis_report(db, report):
    """Save or update the analysis report without duplication."""

    current_hash = report["source_references"][0][
        "document_sha256"
    ]

    report_filter = {
        "company_symbol": COMPANY_SYMBOL,
        "analysis_type": ANALYSIS_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "current_period": CURRENT_PERIOD,
        "comparison_period": PREVIOUS_PERIOD,
        "document_sha256": current_hash,
        "consolidation": CONSOLIDATION,
    }

    report_document = {
        **report,
        "current_period": CURRENT_PERIOD,
        "comparison_period": PREVIOUS_PERIOD,
        "document_sha256": current_hash,
        "report_status": "generated",
    }

    result = db.intelligence_reports.update_one(
        report_filter,
        {
            "$set": report_document,
            "$setOnInsert": {
                "created_at": datetime.now(timezone.utc),
            },
        },
        upsert=True,
    )

    return result


# ============================================================
# DISPLAY ANALYSIS
# ============================================================

def display_analysis(report):
    """Print the financial analysis in a readable format."""

    growth = report["growth_analysis"]

    profitability = report["profitability_analysis"]

    print("\n" + "=" * 75)
    print("COMPANY LENS - FINANCIAL INTELLIGENCE REPORT")
    print("=" * 75)

    print("Company:", COMPANY_SYMBOL)

    print(
        "Current period:",
        CURRENT_PERIOD,
    )

    print(
        "Comparison period:",
        PREVIOUS_PERIOD,
    )

    print(
        "Consolidation:",
        CONSOLIDATION,
    )

    print("\n1. FINANCIAL GROWTH ANALYSIS")

    display_metrics = [
        ("Revenue", "revenue_from_operations"),
        ("Total Income", "total_income"),
        ("Total Expenses", "total_expenses"),
        ("Profit After Tax", "profit_after_tax"),
        ("Profit for the Year", "profit_for_the_year"),
        (
            "Owners' Profit",
            "profit_attributable_to_owners",
        ),
        ("Basic EPS", "basic_eps"),
    ]

    for label, metric in display_metrics:

        data = growth[metric]

        print(
            f"{label}: "
            f"{format_percentage(data['percentage_change'])}"
        )

    print("\n2. PROFITABILITY ANALYSIS")

    for metric, data in profitability.items():

        print(
            f"{metric}: "
            f"FY {CURRENT_PERIOD} = "
            f"{data['current_period']}% | "
            f"FY {PREVIOUS_PERIOD} = "
            f"{data['previous_period']}% | "
            f"Change = "
            f"{data['percentage_point_change']:+.2f} pp"
        )

    print("\n3. BUSINESS INSIGHTS")

    for index, insight in enumerate(
        report["business_insights"],
        start=1,
    ):

        print(
            f"{index}. [{insight['category'].upper()}] "
            f"{insight['title']}"
        )

        print(
            "   ",
            insight["observation"],
        )

    print("\n4. SOURCE REFERENCES")

    for source in report["source_references"]:

        print(
            f"- {source['period']}: "
            f"Printed page {source['printed_page_number']} | "
            f"PDF page index {source['pdf_page_index']} | "
            f"{source['validation_status']}"
        )

    print("\nInput validation status:")
    print(report["input_validation_status"])

    print("\nAnalysis method:")
    print(report["analysis_method"])

    print("=" * 75)


# ============================================================
# MAIN WORKFLOW
# ============================================================

def main():

    client, db = connect_to_mongodb()

    try:

        print("\nCOMPANY LENS - FINANCIAL ANALYZER")
        print("=" * 75)

        # ----------------------------------------------------
        # 1. Locate the annual report
        # ----------------------------------------------------

        filing = db.filings.find_one({
            "company_symbol": COMPANY_SYMBOL,
            "filing_title": FILING_TITLE,
        })

        if not filing:

            raise ValueError(
                "Reliance annual report not found in MongoDB."
            )

        document_sha256 = filing.get("sha256")

        if not document_sha256:

            raise ValueError(
                "Annual report SHA256 is missing."
            )

        # ----------------------------------------------------
        # 2. Load validated current-period data
        # ----------------------------------------------------

        current_records = load_validated_financial_data(
            db,
            document_sha256,
            CURRENT_PERIOD,
        )

        # ----------------------------------------------------
        # 3. Load validated comparison-period data
        # ----------------------------------------------------

        previous_records = load_validated_financial_data(
            db,
            document_sha256,
            PREVIOUS_PERIOD,
        )

        current_values = build_period_values(
            current_records
        )

        previous_values = build_period_values(
            previous_records
        )

        print(
            "\nValidated metrics loaded:",
            len(current_values) + len(previous_values),
        )

        # ----------------------------------------------------
        # 4. Build the intelligence report
        # ----------------------------------------------------

        report = build_analysis_report(
            current_records,
            previous_records,
            current_values,
            previous_values,
        )

        # ----------------------------------------------------
        # 5. Save report in MongoDB
        # ----------------------------------------------------

        save_result = save_analysis_report(
            db,
            report,
        )

        # ----------------------------------------------------
        # 6. Display report
        # ----------------------------------------------------

        display_analysis(report)

        print("\nDATABASE STORAGE")

        print(
            "Report collection: intelligence_reports"
        )

        print(
            "Inserted:",
            save_result.upserted_id is not None,
        )

        print(
            "Modified:",
            save_result.modified_count,
        )

        print(
            "\nFinancial intelligence analysis completed."
        )

    except Exception as error:

        print(
            "\nFINANCIAL ANALYSIS ERROR:",
            str(error),
        )

        raise

    finally:

        client.close()


if __name__ == "__main__":
    main()
