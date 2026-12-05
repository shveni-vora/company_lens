"""
Evidence-first validator for generalized PDF-text financial candidates.

The validator is deliberately conservative:
- Re-parses the exact source page and compares candidate value, period, unit,
  metric and consolidation basis.
- Verifies the matching extracted_evidence record and source URL/hash/page.
- Flags conflicting duplicate metric-period values.
- Runs accounting arithmetic only when every required component is present
  in the same document, period, consolidation basis and unit.
- Does not infer missing values or supersede source records automatically.

Preview is read-only. Pass --write to persist validation statuses.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import get_project_symbols
from pipeline.generalized_financial_extractor import parse_candidate_page


def _same_number(left, right, tolerance=0.01):
    try:
        return abs(float(left) - float(right)) <= tolerance
    except (TypeError, ValueError):
        return False


def _source_candidate_matches(record, page):
    if (
        page.get("company_symbol") != record.get("company_symbol")
        or page.get("document_sha256") != record.get("document_sha256")
        or page.get("page_number") != record.get("page_number")
        or page.get("document_url") != record.get("document_url")
    ):
        return False

    candidates, _ = parse_candidate_page(page)
    return any(
        item.get("metric") == record.get("metric")
        and item.get("period_label") == record.get("period_label")
        and item.get("consolidation") == record.get("consolidation")
        and item.get("unit") == record.get("unit")
        and item.get("source_excerpt") == record.get("source_excerpt")
        and _same_number(item.get("metric_value"), record.get("metric_value"))
        for item in candidates
    )


def _accounting_checks(records):
    """Check only relationships whose full operands share source context."""
    checks = []
    values = {item.get("metric"): item for item in records}
    relationships = [
        (
            "total_income",
            ("revenue_from_operations", "other_income"),
            lambda a, b: a + b,
        ),
        (
            "profit_before_tax",
            ("total_income", "total_expenses"),
            lambda a, b: a - b,
        ),
    ]
    for target, operands, calculate in relationships:
        if target not in values or not all(name in values for name in operands):
            continue
        involved = [values[target], *(values[name] for name in operands)]
        same_context = len({
            (
                item.get("document_sha256"),
                item.get("page_number"),
                item.get("period_label"),
                item.get("consolidation"),
                item.get("unit"),
            )
            for item in involved
        }) == 1
        if not same_context:
            continue
        expected = calculate(
            values[operands[0]]["metric_value"],
            values[operands[1]]["metric_value"],
        )
        actual = values[target]["metric_value"]
        checks.append({
            "check": target,
            "actual": actual,
            "expected": expected,
            "passed": _same_number(actual, expected),
        })
    return checks


def validate_company(db, symbol, persist=False):
    query = {
        "company_symbol": symbol,
        "extraction_method": "page_text_table_candidate",
        "validation_status": {"$in": ["pending", "pending_review", "validated"]},
        "superseded_at": {"$exists": False},
    }
    records = list(db.financial_data.find(query))
    if not records:
        return {"company_symbol": symbol, "candidates": 0, "validated": 0, "pending_review": 0, "rejected": 0}

    duplicate_groups = defaultdict(list)
    for record in records:
        duplicate_groups[(
            record.get("metric"),
            record.get("period_label"),
            record.get("consolidation"),
        )].append(record)

    duplicate_conflicts = set()
    for key, items in duplicate_groups.items():
        values = {
            (item.get("metric_value"), item.get("unit"))
            for item in items
        }
        if len(values) > 1:
            duplicate_conflicts.add(key)

    context_groups = defaultdict(list)
    for record in records:
        context_groups[(
            record.get("document_sha256"),
            record.get("period_label"),
            record.get("consolidation"),
            record.get("unit"),
        )].append(record)

    accounting_results = {}
    for context, items in context_groups.items():
        for check in _accounting_checks(items):
            accounting_results[(context, check["check"])] = check

    summary = {"company_symbol": symbol, "candidates": len(records), "validated": 0, "pending_review": 0, "rejected": 0}
    timestamp = datetime.now(timezone.utc)

    for record in records:
        key = (
            record.get("metric"),
            record.get("period_label"),
            record.get("consolidation"),
        )
        reasons = []
        page = db.document_pages.find_one({
            "company_symbol": symbol,
            "document_sha256": record.get("document_sha256"),
            "page_number": record.get("page_number"),
        })
        if not page:
            reasons.append("Source page record not found.")
        elif not _source_candidate_matches(record, page):
            reasons.append("Candidate value/context could not be re-parsed from the exact source page.")

        evidence = db.extracted_evidence.find_one({
            "document_sha256": record.get("document_sha256"),
            "page_number": record.get("page_number"),
            "metric": record.get("metric"),
            "period_label": record.get("period_label"),
        })
        if not evidence:
            reasons.append("Matching extracted_evidence record not found.")
        else:
            checks = [
                _same_number(evidence.get("metric_value"), record.get("metric_value")),
                evidence.get("unit") == record.get("unit"),
                evidence.get("source_url") == record.get("document_url"),
                evidence.get("document_sha256") == record.get("document_sha256"),
                evidence.get("page_number") == record.get("page_number"),
                evidence.get("source_excerpt") == record.get("source_excerpt"),
                evidence.get("consolidation") == record.get("consolidation"),
            ]
            if not all(checks):
                reasons.append("Financial record and evidence metadata/value do not match.")

        if key in duplicate_conflicts:
            reasons.append("Conflicting values or units exist for this metric, period and consolidation basis.")

        context = (
            record.get("document_sha256"),
            record.get("period_label"),
            record.get("consolidation"),
            record.get("unit"),
        )
        relevant_checks = [
            value for (check_context, _), value in accounting_results.items()
            if check_context == context
        ]
        failed_checks = [item for item in relevant_checks if not item["passed"]]
        if failed_checks:
            reasons.append("A complete accounting relationship check failed.")

        if reasons:
            status = "pending_review" if any(
                "conflicting" in reason.lower()
                or "not found" in reason.lower()
                or "could not be re-parsed" in reason.lower()
                for reason in reasons
            ) else "rejected"
            summary[status] += 1
        else:
            status = "validated"
            summary["validated"] += 1

        validation_report = {
            "validation_status": status,
            "validation_method": "source_page_reparse_and_evidence_consistency",
            "reasons": reasons,
            "accounting_checks": relevant_checks,
            "duplicate_conflict": key in duplicate_conflicts,
            "validated_at": timestamp,
        }
        if persist:
            record_filter = {"_id": record["_id"]}
            db.financial_data.update_one(record_filter, {
                "$set": {
                    "validation_status": status,
                    "validation_report": validation_report,
                    "validated_at": timestamp,
                }
            })
            db.extracted_evidence.update_one(
                {
                    "document_sha256": record.get("document_sha256"),
                    "page_number": record.get("page_number"),
                    "metric": record.get("metric"),
                    "period_label": record.get("period_label"),
                },
                {
                    "$set": {
                        "validation_status": status,
                        "validation_report": validation_report,
                        "validated_at": timestamp,
                    }
                },
            )
    return summary


def main():
    parser = argparse.ArgumentParser(description="Validate generalized financial extraction candidates.")
    parser.add_argument("--company", help="Optional company symbol.")
    parser.add_argument("--write", action="store_true", help="Persist validation outcomes.")
    args = parser.parse_args()

    client, db = connect_to_mongodb()
    try:
        symbols = get_project_symbols(db)
        if args.company:
            symbol = args.company.strip().upper()
            if symbol not in symbols:
                raise ValueError(f"{symbol} is outside the 57-company project cohort.")
            symbols = [symbol]

        totals = defaultdict(int)
        for index, symbol in enumerate(symbols, start=1):
            result = validate_company(db, symbol, persist=args.write)
            print(
                f"[{index}/{len(symbols)}] {symbol}: "
                f"candidates={result['candidates']} "
                f"validated={result['validated']} "
                f"pending_review={result['pending_review']} "
                f"rejected={result['rejected']}"
            )
            for key in ("candidates", "validated", "pending_review", "rejected"):
                totals[key] += result[key]
        print("COHORT TOTALS:", dict(totals))
        if not args.write:
            print("READ-ONLY PREVIEW. Use --write only when MongoDB writes are available.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
