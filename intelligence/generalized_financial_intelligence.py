"""
Generalized Financial Intelligence Engine for the 57-company project cohort.

Consumes only validated, non-superseded financial_data. It does not assume
Reliance, fixed reporting years, page coordinates, or a fixed annual-report
title. Metrics with conflicting source values are excluded rather than
silently choosing one. Consolidated and standalone data are never mixed.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_symbols

ANALYSIS_VERSION = "2.0.0"
ANALYSIS_TYPE = "financial_performance"
CORE_METRICS = ("revenue_from_operations", "profit_after_tax")


def period_order(label):
    text = str(label or "")
    match = re.search(r"(20\d{2})\s*[-/–]\s*(\d{2,4})", text)
    if match:
        end = match.group(2)
        return (int(end) if len(end) == 4 else 2000 + int(end), text)
    years = re.findall(r"20\d{2}", text)
    return (int(years[-1]) if years else -1, text)


def numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def percent_change(current, previous):
    if not numeric(current) or not numeric(previous) or previous == 0:
        return None
    return round((current - previous) / abs(previous) * 100, 2)


def margin(numerator, denominator):
    if not numeric(numerator) or not numeric(denominator) or denominator == 0:
        return None
    return round(numerator / denominator * 100, 2)


def _record_timestamp(record):
    value = record.get("validated_at") or record.get("extracted_at")
    return value.timestamp() if isinstance(value, datetime) else 0


def resolve_metric_period(records):
    """Return one record only if duplicates agree on value and unit."""
    if not records:
        return None, "missing"
    values = {
        (record.get("metric_value"), record.get("unit"))
        for record in records
    }
    if len(values) > 1:
        return None, "conflicting_duplicate_values"
    return max(records, key=_record_timestamp), (
        "duplicate_sources_agree" if len(records) > 1 else "unique_source"
    )


def _source_reference(record, period):
    return {
        "period": period,
        "source_type": "validated_financial_record",
        "document_title": record.get("document_title"),
        "source_url": record.get("document_url") or record.get("source_url"),
        "document_sha256": record.get("document_sha256"),
        "pdf_page_number": record.get("page_number"),
        "page_number_convention": record.get("page_number_convention"),
        "printed_page_number": record.get("printed_page_number"),
        "consolidation": record.get("consolidation"),
        "validation_status": record.get("validation_status"),
        "supporting_metrics": [record.get("metric")],
        "source_excerpt": record.get("source_excerpt"),
    }


def build_company_analysis(db, symbol, consolidation=None):
    query = {
        "company_symbol": symbol,
        "validation_status": "validated",
        "superseded_at": {"$exists": False},
    }
    if consolidation:
        query["consolidation"] = consolidation

    records = list(db.financial_data.find(query))
    available_bases = sorted({
        str(record.get("consolidation"))
        for record in records
        if record.get("consolidation")
    })
    if not consolidation:
        if "consolidated" in available_bases:
            consolidation = "consolidated"
        elif len(available_bases) == 1:
            consolidation = available_bases[0]
        elif len(available_bases) > 1:
            return {
                "company_symbol": symbol,
                "analysis_type": ANALYSIS_TYPE,
                "analysis_version": ANALYSIS_VERSION,
                "report_status": "ambiguous_consolidation",
                "input_validation_status": "ambiguous",
                "consolidation_options": available_bases,
                "limitations": [
                    "Both consolidated and standalone records exist. "
                    "Run the analysis with an explicit consolidation basis."
                ],
                "generated_at": datetime.now(timezone.utc),
            }
        else:
            consolidation = "not_available"

    if consolidation not in {"consolidated", "standalone"}:
        return {
            "company_symbol": symbol,
            "analysis_type": ANALYSIS_TYPE,
            "analysis_version": ANALYSIS_VERSION,
            "report_status": "insufficient_data",
            "input_validation_status": "insufficient_data",
            "consolidation": consolidation,
            "available_consolidation_bases": available_bases,
            "limitations": [
                "A clearly identified consolidated or standalone basis is required; unknown-basis records are not analysed."
            ],
            "generated_at": datetime.now(timezone.utc),
        }

    records = [
        item for item in records
        if item.get("consolidation") == consolidation
    ]

    grouped = defaultdict(list)
    for record in records:
        metric = record.get("metric")
        period = record.get("period_label")
        if metric and period and numeric(record.get("metric_value")):
            grouped[(metric, period)].append(record)

    resolved = {}
    resolution_status = {}
    for key, items in grouped.items():
        selected, status = resolve_metric_period(items)
        resolution_status[key] = status
        if selected is not None:
            resolved[key] = selected

    periods = sorted(
        {period for _, period in resolved},
        key=period_order,
    )
    pair = None
    for index in range(len(periods) - 1, 0, -1):
        current, previous = periods[index], periods[index - 1]
        common_core = [
            metric for metric in CORE_METRICS
            if (metric, current) in resolved and (metric, previous) in resolved
        ]
        if len(common_core) == len(CORE_METRICS):
            revenue_current = resolved[("revenue_from_operations", current)]
            revenue_previous = resolved[("revenue_from_operations", previous)]
            pat_current = resolved[("profit_after_tax", current)]
            pat_previous = resolved[("profit_after_tax", previous)]
            units_match = (
                revenue_current.get("unit") == revenue_previous.get("unit")
                and pat_current.get("unit") == pat_previous.get("unit")
                and revenue_current.get("unit") == pat_current.get("unit")
                and revenue_current.get("document_sha256") == pat_current.get("document_sha256")
                and revenue_previous.get("document_sha256") == pat_previous.get("document_sha256")
            )
            if units_match:
                pair = (current, previous)
                break

    if pair is None:
        return {
            "company_symbol": symbol,
            "analysis_type": ANALYSIS_TYPE,
            "analysis_version": ANALYSIS_VERSION,
            "report_status": "insufficient_data",
            "input_validation_status": "insufficient_data",
            "consolidation": consolidation,
            "available_periods": periods,
            "available_validated_metrics": sorted({
                metric for metric, _ in resolved
            }),
            "duplicate_conflicts": [
                {"metric": metric, "period": period, "status": status}
                for (metric, period), status in resolution_status.items()
                if status == "conflicting_duplicate_values"
            ],
            "limitations": [
                "At least two comparable reporting periods with validated revenue and profit after tax are required.",
                "No financial values were inferred to fill missing periods or metrics.",
            ],
            "generated_at": datetime.now(timezone.utc),
        }

    current_period, previous_period = pair
    current_records = {
        metric: record for (metric, period), record in resolved.items()
        if period == current_period
    }
    previous_records = {
        metric: record for (metric, period), record in resolved.items()
        if period == previous_period
    }

    growth = {}
    for metric in sorted(set(current_records) & set(previous_records)):
        current = current_records[metric]
        previous = previous_records[metric]
        if current.get("unit") != previous.get("unit"):
            continue
        current_value = current["metric_value"]
        previous_value = previous["metric_value"]
        growth[metric] = {
            "current_period_value": current_value,
            "previous_period_value": previous_value,
            "unit": current.get("unit"),
            "absolute_change": round(current_value - previous_value, 4),
            "percentage_change": percent_change(current_value, previous_value),
        }

    current_revenue = current_records["revenue_from_operations"]
    previous_revenue = previous_records["revenue_from_operations"]

    def matched_margin(metric):
        current = current_records.get(metric)
        previous = previous_records.get(metric)
        if not current or not previous:
            return None
        if (
            current.get("unit") != previous.get("unit")
            or current.get("unit") != current_revenue.get("unit")
            or previous.get("unit") != previous_revenue.get("unit")
            or current.get("document_sha256") != current_revenue.get("document_sha256")
            or previous.get("document_sha256") != previous_revenue.get("document_sha256")
        ):
            return None
        current_value = margin(current["metric_value"], current_revenue["metric_value"])
        previous_value = margin(previous["metric_value"], previous_revenue["metric_value"])
        if current_value is None or previous_value is None:
            return None
        return {
            "current_period": current_value,
            "previous_period": previous_value,
            "percentage_point_change": round(current_value - previous_value, 2),
        }

    profitability = {}
    for metric, label in (
        ("profit_after_tax", "net_profit_margin"),
        ("profit_before_tax", "profit_before_tax_margin"),
        ("total_expenses", "expense_to_revenue_ratio"),
    ):
        result = matched_margin(metric)
        if result:
            profitability[label] = result

    insights = []
    revenue_growth = growth.get("revenue_from_operations", {}).get("percentage_change")
    pat_growth = growth.get("profit_after_tax", {}).get("percentage_change")
    margin_change = profitability.get("net_profit_margin", {}).get("percentage_point_change")
    if revenue_growth is not None:
        insights.append({
            "category": "revenue",
            "title": "Revenue movement",
            "observation": f"Revenue from operations changed by {revenue_growth:+.2f}% year over year.",
            "direction": "positive" if revenue_growth > 0 else "negative" if revenue_growth < 0 else "neutral",
        })
    if revenue_growth is not None and pat_growth is not None:
        insights.append({
            "category": "profitability",
            "title": "Profit growth relative to revenue",
            "observation": f"Profit after tax changed by {pat_growth:+.2f}% versus revenue growth of {revenue_growth:+.2f}%.",
            "direction": "positive" if pat_growth > revenue_growth else "negative" if pat_growth < revenue_growth else "neutral",
        })
    if margin_change is not None:
        insights.append({
            "category": "margins",
            "title": "Net profit margin movement",
            "observation": f"Net profit margin changed by {margin_change:+.2f} percentage points.",
            "direction": "positive" if margin_change > 0 else "negative" if margin_change < 0 else "neutral",
        })

    references = []
    for period, period_records in (
        (current_period, current_records),
        (previous_period, previous_records),
    ):
        seen = set()
        for record in period_records.values():
            key = (
                record.get("document_sha256"),
                record.get("page_number"),
                record.get("document_url"),
            )
            if key in seen:
                continue
            seen.add(key)
            references.append(_source_reference(record, period))

    return {
        "company_symbol": symbol,
        "analysis_type": ANALYSIS_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "report_status": "generated",
        "analysis_period": {
            "current_period": current_period,
            "comparison_period": previous_period,
        },
        "current_period": current_period,
        "comparison_period": previous_period,
        "consolidation": consolidation,
        "currency": "INR" if str(current_revenue.get("unit", "")).startswith("INR") else None,
        "value_unit": current_revenue.get("unit"),
        "growth_analysis": growth,
        "profitability_analysis": profitability,
        "business_insights": insights,
        "source_references": references,
        "data_quality": {
            "validated_input_records": len(current_records) + len(previous_records),
            "metrics_compared": len(growth),
            "duplicate_conflicts_excluded": [
                {"metric": metric, "period": period}
                for (metric, period), status in resolution_status.items()
                if status == "conflicting_duplicate_values"
            ],
            "source_records_are_validated": True,
            "units_checked_before_comparison": True,
            "consolidation_basis_is_consistent": True,
        },
        "input_validation_status": "validated",
        "analysis_method": "generalized_validated_metric_comparison",
        "scope": PROJECT_SCOPE_ID,
        "generated_at": datetime.now(timezone.utc),
        "limitations": [
            "Only validated, non-superseded records are analysed.",
            "Conflicting duplicate metric-period values are excluded rather than silently resolved.",
            "Only metrics with matching units across both periods are compared.",
            "Ratios are calculated only when numerator and revenue units match.",
            "Business insights are deterministic descriptions, not forecasts or investment recommendations.",
        ],
    }


def persist_analysis(db, report):
    if report.get("report_status") != "generated":
        return None
    scoped_report = {
        **report,
        "scope": PROJECT_SCOPE_ID,
    }
    key = {
        "company_symbol": scoped_report["company_symbol"],
        "analysis_type": ANALYSIS_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "scope": PROJECT_SCOPE_ID,
        "consolidation": scoped_report["consolidation"],
        "current_period": scoped_report["current_period"],
        "comparison_period": scoped_report["comparison_period"],
    }
    return db.intelligence_reports.replace_one(
        key, scoped_report, upsert=True
    )


def generate_company_financial_intelligence(db, symbol, persist=True):
    report = build_company_analysis(db, symbol)
    if persist and report.get("report_status") == "generated":
        persist_analysis(db, report)
    return report


def generate_project_financial_intelligence():
    client, db = connect_to_mongodb()
    try:
        symbols = get_project_symbols(db)
        results = []
        for index, symbol in enumerate(symbols, start=1):
            report = generate_company_financial_intelligence(db, symbol, persist=True)
            results.append({
                "company_symbol": symbol,
                "status": report.get("report_status"),
                "periods": report.get("analysis_period"),
                "metrics_compared": report.get("data_quality", {}).get("metrics_compared", 0),
            })
            print(f"[{index}/{len(symbols)}] {symbol}: {report.get('report_status')}")
        print("Project cohort:", len(symbols))
        print("Reports generated:", sum(item["status"] == "generated" for item in results))
        print("Insufficient / ambiguous:", sum(item["status"] != "generated" for item in results))
        return results
    finally:
        client.close()


if __name__ == "__main__":
    generate_project_financial_intelligence()
