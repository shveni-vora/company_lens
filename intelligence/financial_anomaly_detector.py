
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb


# ============================================================
# CONFIGURATION
# ============================================================

COMPANY_SYMBOL = "RELIANCE"
CURRENT_PERIOD = "2025-26"
PREVIOUS_PERIOD = "2024-25"
CONSOLIDATION = "consolidated"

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
# DATA LOADING
# ============================================================

def load_validated_financial_data(db):
    """
    Load validated financial metrics for both comparison periods.
    Reject missing or duplicate metric records.
    """

    records = db.financial_data.find({
        "company_symbol": COMPANY_SYMBOL,
        "consolidation": CONSOLIDATION,
        "validation_status": "validated",
        "period_label": {
            "$in": [CURRENT_PERIOD, PREVIOUS_PERIOD]
        },
    })

    financial_data = {
        CURRENT_PERIOD: {},
        PREVIOUS_PERIOD: {},
    }

    for record in records:
        period = record.get("period_label")
        metric = record.get("metric")

        if period not in financial_data:
            continue

        if metric not in REQUIRED_METRICS:
            continue

        if metric in financial_data[period]:
            raise ValueError(
                f"Duplicate validated record: {period} / {metric}"
            )

        value = record.get("metric_value")

        if not isinstance(value, (int, float)):
            raise ValueError(
                f"Invalid numeric value: {period} / {metric}"
            )

        financial_data[period][metric] = record

    for period in [CURRENT_PERIOD, PREVIOUS_PERIOD]:
        missing = [
            metric
            for metric in REQUIRED_METRICS
            if metric not in financial_data[period]
        ]

        if missing:
            raise ValueError(
                f"Missing validated metrics for {period}: {missing}"
            )

    print(
        f"Validated records loaded: "
        f"{len(REQUIRED_METRICS) * 2}"
    )

    return financial_data


# ============================================================
# CALCULATIONS
# ============================================================

def get_value(financial_data, period, metric):
    return financial_data[period][metric]["metric_value"]


def calculate_growth(current_value, previous_value):
    if previous_value == 0:
        return None

    return (
        (current_value - previous_value)
        / abs(previous_value)
    ) * 100


def calculate_percentage_point_change(
    current_value,
    previous_value,
):
    return current_value - previous_value


def calculate_financial_indicators(financial_data):
    """
    Calculate growth rates and profitability ratios.
    """

    current = financial_data[CURRENT_PERIOD]
    previous = financial_data[PREVIOUS_PERIOD]

    growth_metrics = [
        "revenue_from_operations",
        "other_income",
        "total_expenses",
        "profit_after_tax",
        "profit_for_the_year",
        "profit_attributable_to_owners",
        "basic_eps",
        "diluted_eps",
    ]

    indicators = {}

    for metric in growth_metrics:
        current_value = get_value(
            financial_data,
            CURRENT_PERIOD,
            metric,
        )

        previous_value = get_value(
            financial_data,
            PREVIOUS_PERIOD,
            metric,
        )

        indicators[f"{metric}_growth_pct"] = (
            calculate_growth(
                current_value,
                previous_value,
            )
        )

    current_revenue = get_value(
        financial_data,
        CURRENT_PERIOD,
        "revenue_from_operations",
    )

    previous_revenue = get_value(
        financial_data,
        PREVIOUS_PERIOD,
        "revenue_from_operations",
    )

    current_pat = get_value(
        financial_data,
        CURRENT_PERIOD,
        "profit_after_tax",
    )

    previous_pat = get_value(
        financial_data,
        PREVIOUS_PERIOD,
        "profit_after_tax",
    )

    indicators["current_net_profit_margin"] = (
        current_pat / current_revenue * 100
        if current_revenue else None
    )

    indicators["previous_net_profit_margin"] = (
        previous_pat / previous_revenue * 100
        if previous_revenue else None
    )

    indicators["net_profit_margin_change_pp"] = (
        indicators["current_net_profit_margin"]
        - indicators["previous_net_profit_margin"]
        if (
            indicators["current_net_profit_margin"] is not None
            and indicators["previous_net_profit_margin"] is not None
        )
        else None
    )

    return indicators


# ============================================================
# EVIDENCE REFERENCES
# ============================================================

def build_evidence(financial_data, metrics):
    """
    Attach the original source details for every metric
    used in a finding.
    """

    evidence = []

    for period in [CURRENT_PERIOD, PREVIOUS_PERIOD]:
        for metric in metrics:
            record = financial_data[period][metric]

            evidence.append({
                "period": period,
                "metric": metric,
                "value": record["metric_value"],
                "unit": record.get("unit"),
                "document_title": record.get("document_title"),
                "source_url": record.get("document_url"),
                "document_sha256": record.get("document_sha256"),
                "pdf_page_index": record.get("page_number"),
                "printed_page_number": record.get(
                    "printed_page_number"
                ),
                "source_excerpt": record.get("source_excerpt"),
                "validation_status": record.get(
                    "validation_status"
                ),
            })

    return evidence


# ============================================================
# FINDING CREATION
# ============================================================

def create_finding(
    finding_id,
    category,
    severity,
    title,
    observation,
    interpretation,
    metrics,
    financial_data,
    indicators,
):
    return {
        "finding_id": finding_id,
        "category": category,
        "severity": severity,
        "title": title,
        "observation": observation,
        "interpretation": interpretation,
        "metrics": metrics,
        "indicator_values": {
            metric: {
                "current_value": financial_data[
                    CURRENT_PERIOD
                ][metric]["metric_value"],
                "previous_value": financial_data[
                    PREVIOUS_PERIOD
                ][metric]["metric_value"],
                "growth_pct": indicators.get(
                    f"{metric}_growth_pct"
                ),
            }
            for metric in metrics
        },
        "evidence": build_evidence(
            financial_data,
            metrics,
        ),
        "status": "requires_review",
        "detection_method": "deterministic_rule",
    }


# ============================================================
# ANOMALY DETECTION RULES
# ============================================================

def detect_financial_anomalies(
    financial_data,
    indicators,
):
    """
    Apply transparent financial screening rules.

    Severity:
    HIGH      - substantial negative movement
    MEDIUM    - material movement requiring review
    WATCHLIST - unusual movement to monitor
    POSITIVE  - favourable divergence, not a negative anomaly
    """

    findings = []

    revenue_growth = indicators[
        "revenue_from_operations_growth_pct"
    ]

    expense_growth = indicators[
        "total_expenses_growth_pct"
    ]

    other_income_growth = indicators[
        "other_income_growth_pct"
    ]

    pat_growth = indicators[
        "profit_after_tax_growth_pct"
    ]

    margin_change = indicators[
        "net_profit_margin_change_pp"
    ]

    # --------------------------------------------------------
    # RULE 1: Revenue decline
    # --------------------------------------------------------

    if revenue_growth is not None and revenue_growth < 0:

        severity = (
            "HIGH"
            if revenue_growth <= -5
            else "WATCHLIST"
        )

        findings.append(
            create_finding(
                finding_id="REV_001",
                category="REVENUE",
                severity=severity,
                title="Revenue declined year over year",
                observation=(
                    f"Revenue from operations changed by "
                    f"{revenue_growth:+.2f}%."
                ),
                interpretation=(
                    "A decline in operating revenue deserves "
                    "review of business performance, demand, "
                    "and segment-level disclosures."
                ),
                metrics=["revenue_from_operations"],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    # --------------------------------------------------------
    # RULE 2: Expenses growing materially faster than revenue
    # --------------------------------------------------------

    if (
        revenue_growth is not None
        and expense_growth is not None
    ):

        expense_growth_gap = (
            expense_growth - revenue_growth
        )

        if expense_growth_gap >= 5:
            severity = "HIGH"

        elif expense_growth_gap >= 2:
            severity = "MEDIUM"

        else:
            severity = None

        if severity:
            findings.append(
                create_finding(
                    finding_id="EXP_001",
                    category="EXPENSES",
                    severity=severity,
                    title="Expenses materially outpaced revenue",
                    observation=(
                        f"Expenses grew by {expense_growth:+.2f}%, "
                        f"while revenue grew by "
                        f"{revenue_growth:+.2f}%. "
                        f"Growth gap: {expense_growth_gap:.2f} "
                        f"percentage points."
                    ),
                    interpretation=(
                        "The difference may indicate cost pressure. "
                        "Review expense composition and operating "
                        "segments before drawing conclusions."
                    ),
                    metrics=[
                        "revenue_from_operations",
                        "total_expenses",
                    ],
                    financial_data=financial_data,
                    indicators=indicators,
                )
            )

    # --------------------------------------------------------
    # RULE 3: Unusually fast growth in other income
    # --------------------------------------------------------

    if (
        other_income_growth is not None
        and revenue_growth is not None
        and other_income_growth >= 25
        and other_income_growth - revenue_growth >= 15
    ):
        findings.append(
            create_finding(
                finding_id="INC_001",
                category="OTHER_INCOME",
                severity="WATCHLIST",
                title="Other income grew much faster than revenue",
                observation=(
                    f"Other income grew by "
                    f"{other_income_growth:+.2f}%, compared with "
                    f"revenue growth of {revenue_growth:+.2f}%."
                ),
                interpretation=(
                    "Review the composition of other income to "
                    "understand whether the increase reflects "
                    "recurring income, investment-related income, "
                    "or other non-operating items."
                ),
                metrics=[
                    "other_income",
                    "revenue_from_operations",
                ],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    # --------------------------------------------------------
    # RULE 4: Profit declining despite revenue growth
    # --------------------------------------------------------

    if (
        pat_growth is not None
        and revenue_growth is not None
        and pat_growth < -2
        and revenue_growth > 0
    ):
        findings.append(
            create_finding(
                finding_id="PROFIT_001",
                category="PROFITABILITY",
                severity="HIGH",
                title="Profit declined despite revenue growth",
                observation=(
                    f"Revenue grew by {revenue_growth:+.2f}%, "
                    f"while profit after tax changed by "
                    f"{pat_growth:+.2f}%."
                ),
                interpretation=(
                    "This divergence warrants investigation of "
                    "expenses, margins, financing costs, taxes, "
                    "and other reported factors."
                ),
                metrics=[
                    "revenue_from_operations",
                    "profit_after_tax",
                ],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    # --------------------------------------------------------
    # RULE 5: Net profit margin deterioration
    # --------------------------------------------------------

    if margin_change is not None and margin_change <= -1:

        severity = (
            "HIGH"
            if margin_change <= -3
            else "MEDIUM"
        )

        findings.append(
            create_finding(
                finding_id="MARGIN_001",
                category="PROFITABILITY",
                severity=severity,
                title="Net profit margin deteriorated",
                observation=(
                    f"Net profit margin changed by "
                    f"{margin_change:+.2f} percentage points."
                ),
                interpretation=(
                    "A sustained margin decline can indicate "
                    "pressure on profitability. Review cost "
                    "structure and reported business factors."
                ),
                metrics=[
                    "revenue_from_operations",
                    "profit_after_tax",
                ],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    # --------------------------------------------------------
    # RULE 6: Profit growing materially faster than revenue
    # --------------------------------------------------------

    if (
        pat_growth is not None
        and revenue_growth is not None
        and pat_growth - revenue_growth >= 5
    ):
        findings.append(
            create_finding(
                finding_id="PROFIT_002",
                category="POSITIVE_DIVERGENCE",
                severity="POSITIVE",
                title="Profit growth outpaced revenue growth",
                observation=(
                    f"Profit after tax grew by {pat_growth:+.2f}%, "
                    f"compared with revenue growth of "
                    f"{revenue_growth:+.2f}%."
                ),
                interpretation=(
                    "This is a favourable divergence. Review "
                    "margin movement and other reported factors "
                    "to understand the drivers."
                ),
                metrics=[
                    "revenue_from_operations",
                    "profit_after_tax",
                ],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    # --------------------------------------------------------
    # RULE 7: Net profit margin improvement
    # --------------------------------------------------------

    if margin_change is not None and margin_change >= 1:

        findings.append(
            create_finding(
                finding_id="MARGIN_002",
                category="POSITIVE_DIVERGENCE",
                severity="POSITIVE",
                title="Net profit margin improved",
                observation=(
                    f"Net profit margin improved by "
                    f"{margin_change:+.2f} percentage points."
                ),
                interpretation=(
                    "This is a favourable movement in the "
                    "reported figures. Further analysis is needed "
                    "to identify its underlying drivers."
                ),
                metrics=[
                    "revenue_from_operations",
                    "profit_after_tax",
                ],
                financial_data=financial_data,
                indicators=indicators,
            )
        )

    return findings


# ============================================================
# REPORT GENERATION
# ============================================================

def build_anomaly_report(
    financial_data,
    indicators,
    findings,
):
    high_count = sum(
        1 for item in findings
        if item["severity"] == "HIGH"
    )

    medium_count = sum(
        1 for item in findings
        if item["severity"] == "MEDIUM"
    )

    watchlist_count = sum(
        1 for item in findings
        if item["severity"] == "WATCHLIST"
    )

    positive_count = sum(
        1 for item in findings
        if item["severity"] == "POSITIVE"
    )

    return {
        "company_symbol": COMPANY_SYMBOL,
        "report_type": "financial_anomaly_detection",
        "current_period": CURRENT_PERIOD,
        "comparison_period": PREVIOUS_PERIOD,
        "consolidation": CONSOLIDATION,
        "analysis_version": ANALYSIS_VERSION,
        "analysis_method": "deterministic_rule_based_screening",
        "input_validation_status": "validated",
        "generated_at": datetime.now(timezone.utc),
        "summary": {
            "total_findings": len(findings),
            "high_severity": high_count,
            "medium_severity": medium_count,
            "watchlist": watchlist_count,
            "positive_divergences": positive_count,
            "negative_anomalies_identified": (
                high_count + medium_count
            ),
        },
        "indicators": indicators,
        "findings": findings,
        "limitations": [
            "Findings are screening signals, not proof of misconduct.",
            "Only two annual reporting periods are compared.",
            "The detector does not yet use segment-level data.",
            "Industry benchmarks and peer comparisons are not included.",
            "A human review of the cited source documents is required.",
        ],
    }


# ============================================================
# DATABASE STORAGE
# ============================================================

def save_anomaly_report(db, report):
    """
    Update the same report for the same company and periods.
    """

    report_filter = {
        "company_symbol": COMPANY_SYMBOL,
        "report_type": "financial_anomaly_detection",
        "current_period": CURRENT_PERIOD,
        "comparison_period": PREVIOUS_PERIOD,
        "consolidation": CONSOLIDATION,
        "analysis_version": ANALYSIS_VERSION,
    }

    result = db.intelligence_reports.update_one(
        report_filter,
        {"$set": report},
        upsert=True,
    )

    print("\nDATABASE STORAGE")
    print("Collection: intelligence_reports")
    print(f"Inserted: {result.upserted_id is not None}")
    print(f"Modified: {result.modified_count}")


# ============================================================
# DISPLAY
# ============================================================

def display_report(report):
    print("\n" + "=" * 75)
    print("COMPANY LENS - FINANCIAL ANOMALY DETECTOR")
    print("=" * 75)

    print(f"Company: {COMPANY_SYMBOL}")
    print(f"Current period: {CURRENT_PERIOD}")
    print(f"Comparison period: {PREVIOUS_PERIOD}")
    print(f"Consolidation: {CONSOLIDATION}")

    summary = report["summary"]

    print("\n1. DETECTION SUMMARY")
    print("-" * 75)
    print(f"Total findings: {summary['total_findings']}")
    print(f"High severity: {summary['high_severity']}")
    print(f"Medium severity: {summary['medium_severity']}")
    print(f"Watchlist: {summary['watchlist']}")
    print(f"Positive divergences: {summary['positive_divergences']}")

    print("\n2. FINANCIAL INDICATORS")
    print("-" * 75)

    for name, value in report["indicators"].items():
        if value is None:
            print(f"{name}: Not available")
        elif "growth_pct" in name:
            print(f"{name}: {value:+.2f}%")
        elif "change_pp" in name:
            print(f"{name}: {value:+.2f} percentage points")
        else:
            print(f"{name}: {value:.2f}%")

    print("\n3. FINDINGS")
    print("-" * 75)

    if not report["findings"]:
        print("No findings triggered by the configured screening rules.")

    for index, finding in enumerate(report["findings"], start=1):
        print(
            f"\n{index}. [{finding['severity']}] "
            f"{finding['title']}"
        )
        print(f"Category: {finding['category']}")
        print(f"Observation: {finding['observation']}")
        print(f"Interpretation: {finding['interpretation']}")
        print("Evidence:")

        for source in finding["evidence"]:
            print(
                f"  - {source['period']} | "
                f"{source['metric']} = {source['value']} "
                f"{source.get('unit') or ''}"
            )
            print(
                f"    Printed page: "
                f"{source.get('printed_page_number')} | "
                f"PDF page index: "
                f"{source.get('pdf_page_index')}"
            )
            print(f"    URL: {source.get('source_url')}")

    print("\n4. IMPORTANT LIMITATIONS")
    print("-" * 75)

    for limitation in report["limitations"]:
        print(f"- {limitation}")

    print("\n" + "=" * 75)
    print("ANALYSIS COMPLETED")
    print("=" * 75)


# ============================================================
# MAIN
# ============================================================

def main():
    print("\nConnecting to Company Lens database...")

    client, db = connect_to_mongodb()

    try:
        print("\nLoading validated financial records...")

        financial_data = load_validated_financial_data(db)

        print("\nCalculating financial indicators...")

        indicators = calculate_financial_indicators(
            financial_data
        )

        print("\nRunning anomaly detection rules...")

        findings = detect_financial_anomalies(
            financial_data,
            indicators,
        )

        report = build_anomaly_report(
            financial_data,
            indicators,
            findings,
        )

        display_report(report)

        save_anomaly_report(db, report)

    finally:
        client.close()
        print("\nMongoDB connection closed.")


if __name__ == "__main__":
    main()
