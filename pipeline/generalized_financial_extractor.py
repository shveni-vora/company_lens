"""
Generalized, conservative financial statement candidate extractor.

This module consumes the existing page-level PDF text archive. It does not
assume a company, annual-report title, PDF page index, statement coordinates,
financial year, or consolidation basis. Candidate values are always saved as
pending validation; this module never marks a value as validated.

Run a read-only preview:
    python -m pipeline.generalized_financial_extractor

Persist pending candidates only after database writes are available:
    python -m pipeline.generalized_financial_extractor --write
"""
from __future__ import annotations

import argparse
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from itertools import groupby

from database.mongodb import connect_to_mongodb
from database.project_scope import get_project_symbols


NUMBER_RE = re.compile(
    r"(?<![A-Za-z0-9])\(?-?\d[\d,]*(?:\.\d+)?\)?(?![A-Za-z0-9])"
)
PERIOD_RE = re.compile(
    r"\b(?:FY|financial\s+year)\s*(20\d{2})\s*[-/–]\s*(\d{2,4})\b",
    re.IGNORECASE,
)
YEAR_RANGE_RE = re.compile(r"\b(20\d{2})\s*[-/–]\s*(\d{2,4})\b")
DATE_YEAR_RE = re.compile(
    r"\b(?:31\s*(?:st)?\s*March|March\s*31(?:st)?)\s*,?\s*(20\d{2})\b",
    re.IGNORECASE,
)

METRIC_ALIASES = {
    "revenue_from_operations": (
        "revenue from operations",
        "revenue from operation",
        "revenue from sale of products and services",
        "revenue from sale of products",
    ),
    "other_income": ("other income",),
    "total_income": ("total income",),
    "total_expenses": ("total expenses", "total expenditure"),
    "profit_before_tax": (
        "profit before tax",
        "profit before share of profit of associates and tax",
    ),
    "profit_after_tax": (
        "profit after tax",
        "profit for the period after tax",
        "profit for the year after tax",
        "profit for the period",
    ),
    "profit_for_the_year": (
        "profit for the year",
    ),
    "share_of_profit_of_associates_and_jvs": (
        "share of profit of associates and joint ventures",
        "share of profit of associates",
        "share of profit or loss of associates and joint ventures",
    ),
    "profit_attributable_to_owners": (
        "profit attributable to owners of the company",
        "owners of the company",
    ),
    "profit_attributable_to_nci": (
        "profit attributable to non controlling interests",
        "non controlling interest",
        "non controlling interests",
    ),
    "basic_eps": (
        "basic earnings per share",
        "earnings per equity share basic",
        "basic eps",
    ),
    "diluted_eps": (
        "diluted earnings per share",
        "earnings per equity share diluted",
        "diluted eps",
    ),
}

EPS_METRICS = {"basic_eps", "diluted_eps"}


def normalize_text(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def parse_number(token):
    value = token.replace(",", "").strip()
    negative = value.startswith("(") and value.endswith(")")
    if negative:
        value = value[1:-1]
    number = float(value)
    if negative:
        number = -number
    return int(number) if number.is_integer() else number


def extract_periods(text):
    """Return explicitly labelled periods in document order; do not infer."""
    found = []
    for match in PERIOD_RE.finditer(text or ""):
        start, end = match.groups()
        end = end[-2:]
        label = f"{start}-{end}"
        if label not in found:
            found.append(label)
    if len(found) >= 2:
        return found[:2]

    for match in YEAR_RANGE_RE.finditer(text or ""):
        start, end = match.groups()
        end = end[-2:]
        label = f"{start}-{end}"
        if label not in found:
            found.append(label)
        if len(found) == 2:
            return found

    if len(found) < 2:
        years = []
        for match in DATE_YEAR_RE.finditer(text or ""):
            year = int(match.group(1))
            label = f"{year - 1}-{str(year)[-2:]}"
            if label not in years:
                years.append(label)
        found.extend(label for label in years if label not in found)

    return found[:2]


def detect_consolidation(text):
    normalized = normalize_text(text)
    has_consolidated = "consolidated" in normalized
    has_standalone = any(
        phrase in normalized
        for phrase in ("standalone", "stand alone", "separate financial statements")
    )
    if has_consolidated == has_standalone:
        return None
    return "consolidated" if has_consolidated else "standalone"


def detect_unit(text, metric):
    if metric in EPS_METRICS:
        if re.search(r"(?:₹|rs\.?|inr)\s*(?:per\s+share|/\s*share)", text or "", re.I):
            return "INR/share", 1.0
        if "earnings per share" in (text or "").lower() or "eps" in (text or "").lower():
            return "INR/share", 1.0
        return None, None

    value = text or ""
    if re.search(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?(?:crore|crores|cr)\b|\bin\s+(?:₹|rs\.?|inr)?\s*crore", value, re.I):
        return "INR crore", 1.0
    if re.search(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?million\b|\bin\s+million\b", value, re.I):
        return "INR crore", 0.1
    if re.search(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?lakh\b|\bin\s+lakhs?\b", value, re.I):
        return "INR crore", 0.01
    if re.search(r"(?:₹|rs\.?|inr)\s*(?:in\s*)?billion\b|\bin\s+billion\b", value, re.I):
        return "INR crore", 100.0
    return None, None


def find_metric(line):
    normalized = normalize_text(line)
    matches = []
    for metric, aliases in METRIC_ALIASES.items():
        for alias in aliases:
            if normalize_text(alias) in normalized:
                matches.append(metric)
                break
    # A row that could represent multiple metrics is not auto-classified.
    return matches[0] if len(matches) == 1 else None


def parse_candidate_page(page):
    text = page.get("page_text") or ""
    if len(text.strip()) < 40:
        return [], "page_text_too_short"

    consolidation = detect_consolidation(text)
    if consolidation is None:
        return [], "consolidation_basis_ambiguous"

    periods = extract_periods(text)
    if len(periods) != 2:
        return [], "two_explicit_comparison_periods_not_found"

    candidates = []
    for raw_line in text.splitlines():
        line = " ".join(raw_line.split())
        metric = find_metric(line)
        if not metric:
            continue

        number_tokens = NUMBER_RE.findall(line)
        if len(number_tokens) != 2:
            continue

        unit, multiplier = detect_unit(text, metric)
        if not unit:
            continue

        try:
            values = [parse_number(token) * multiplier for token in number_tokens]
        except (TypeError, ValueError):
            continue

        candidates.extend([
            {
                "company_symbol": page.get("company_symbol"),
                "metric": metric,
                "metric_value": values[index],
                "unit": unit,
                "period_type": "financial_year",
                "period_label": periods[index],
                "consolidation": consolidation,
                "document_url": page.get("document_url"),
                "document_sha256": page.get("document_sha256"),
                "page_number": page.get("page_number"),
                "page_number_convention": "1-based PDF page number",
                "printed_page_number": None,
                "source_excerpt": line[:2000],
                "extraction_method": "page_text_table_candidate",
                "validation_status": "pending",
                "quality_flags": [
                    "Candidate parsed from extracted PDF page text.",
                    "Requires source-evidence and accounting validation.",
                    "Printed page number was not inferred.",
                ],
                "extracted_at": datetime.now(timezone.utc),
            }
            for index in range(2)
        ])
    return candidates, ("candidate_rows_found" if candidates else "no_unambiguous_metric_rows")


def build_candidates(db, symbols):
    candidates = []
    page_status = Counter()
    query = {
        "company_symbol": {"$in": symbols},
        "has_text": True,
        "page_text": {"$type": "string"},
        "document_sha256": {"$type": "string"},
    }
    cursor = db.document_pages.find(
        query,
        {
            "_id": 0,
            "company_symbol": 1,
            "document_sha256": 1,
            "document_url": 1,
            "page_number": 1,
            "page_text": 1,
        },
    ).sort([("company_symbol", 1), ("document_sha256", 1), ("page_number", 1)])

    for _, page_group in groupby(
        cursor,
        key=lambda item: (item.get("company_symbol"), item.get("document_sha256")),
    ):
        for page in page_group:
            page_candidates, status = parse_candidate_page(page)
            page_status[status] += 1
            candidates.extend(page_candidates)

    duplicate_groups = defaultdict(list)
    for item in candidates:
        key = (
            item["company_symbol"],
            item["metric"],
            item["period_label"],
            item["consolidation"],
        )
        duplicate_groups[key].append(item)

    for group in duplicate_groups.values():
        if len({item.get("document_sha256") for item in group}) > 1:
            for item in group:
                item["quality_flags"].append(
                    "Multiple source documents contain this metric-period; "
                    "resolve duplicates or supersession before validation."
                )
                item["duplicate_candidate"] = True

    return candidates, page_status


def persist_candidates(db, candidates):
    """Persist pending candidates without downgrading verified or superseded records."""
    financial_count = 0
    evidence_count = 0
    skipped_verified = 0
    skipped_superseded = 0
    for item in candidates:
        financial = dict(item)
        financial_key = {
            key: item.get(key)
            for key in (
                "company_symbol", "document_sha256", "page_number",
                "metric", "period_label", "consolidation",
            )
        }
        evidence_key = {
            key: item.get(key)
            for key in (
                "document_sha256", "page_number", "metric", "period_label",
            )
        }
        existing_financial = db.financial_data.find_one(financial_key)
        existing_evidence = db.extracted_evidence.find_one(evidence_key)
        if (
            (existing_financial and existing_financial.get("superseded_at"))
            or (existing_evidence and existing_evidence.get("superseded_at"))
        ):
            skipped_superseded += 1
            continue
        if (
            (existing_financial and existing_financial.get("validation_status") == "validated")
            or (existing_evidence and existing_evidence.get("validation_status") == "validated")
        ):
            skipped_verified += 1
            continue

        db.financial_data.update_one(
            financial_key,
            {"$set": financial, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
        financial_count += 1

        evidence = {
            "company_symbol": item["company_symbol"],
            "metric": item["metric"],
            "metric_value": item["metric_value"],
            "unit": item["unit"],
            "period_label": item["period_label"],
            "consolidation": item["consolidation"],
            "source_url": item.get("document_url"),
            "document_url": item.get("document_url"),
            "document_sha256": item.get("document_sha256"),
            "page_number": item.get("page_number"),
            "page_number_convention": item.get("page_number_convention"),
            "printed_page_number": None,
            "source_excerpt": item.get("source_excerpt"),
            "extraction_method": item["extraction_method"],
            "validation_status": "pending",
            "quality_flags": item.get("quality_flags", []),
            "extracted_at": item["extracted_at"],
        }
        evidence_key = {
            key: evidence.get(key)
            for key in (
                "document_sha256", "page_number", "metric",
                "period_label",
            )
        }
        db.extracted_evidence.update_one(
            evidence_key,
            {"$set": evidence, "$setOnInsert": {"created_at": datetime.now(timezone.utc)}},
            upsert=True,
        )
        evidence_count += 1
    return {
        "financial_records": financial_count,
        "evidence_records": evidence_count,
        "skipped_verified": skipped_verified,
        "skipped_superseded": skipped_superseded,
    }


def main():
    parser = argparse.ArgumentParser(description="Conservative 57-company financial PDF text extractor.")
    parser.add_argument("--company", help="Optional company symbol.")
    parser.add_argument("--write", action="store_true", help="Persist candidates as pending validation.")
    args = parser.parse_args()

    client, db = connect_to_mongodb()
    try:
        symbols = get_project_symbols(db)
        if args.company:
            requested = args.company.strip().upper()
            if requested not in symbols:
                raise ValueError(f"{requested} is outside the configured 57-company project cohort.")
            symbols = [requested]

        candidates, page_status = build_candidates(db, symbols)
        print("Project companies scanned:", len(symbols))
        print("Pages evaluated:", sum(page_status.values()))
        print("Page outcomes:", dict(page_status))
        print("Financial candidates:", len(candidates))
        print("Distinct companies with candidates:", len({
            item["company_symbol"] for item in candidates
        }))
        print("Candidate values are pending validation; no value is auto-validated.")

        if args.write:
            summary = persist_candidates(db, candidates)
            print("Persisted pending candidates:", summary)
        else:
            print("READ-ONLY PREVIEW. Re-run with --write only when MongoDB writes are available.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
