
"""
Company Lens - Research Quality Evaluator
Version: 1.0.0

Purpose:
- Evaluate persisted Company Lens research records.
- Measure evidence validity and source traceability.
- Identify missing page references and financial periods.
- Check source excerpts and supporting evidence.
- Calculate a transparent research quality score.
- Persist the evaluation alongside the original research record.

This module does not make AI calls and does not modify
the original financial or strategic findings.
"""

from datetime import datetime, timezone
import json
import re

from database.mongodb import connect_to_mongodb


EVALUATOR_VERSION = "1.0.0"

QUALITY_THRESHOLDS = {
    "high": 90,
    "acceptable": 75,
    "needs_review": 0,
}

DIMENSION_WEIGHTS = {
    "evidence_validity": 20,
    "source_traceability": 25,
    "page_traceability": 20,
    "period_attribution": 15,
    "excerpt_completeness": 20,
}


# ============================================================
# 1. GENERAL VALIDATION HELPERS
# ============================================================

def is_present(value):
    """Check whether a value is meaningfully present."""

    if value is None:
        return False

    if isinstance(value, str):
        return bool(value.strip())

    if isinstance(value, (list, tuple, dict, set)):
        return len(value) > 0

    return True


def is_valid_sha256(value):
    """Check whether a document hash has SHA256 format."""

    if not isinstance(value, str):
        return False

    return re.fullmatch(
        r"[a-fA-F0-9]{64}",
        value.strip()
    ) is not None


def is_valid_page_number(value):
    """
    Accept zero-based PDF page indices and printed page numbers.

    Page zero is valid because PDF indexing is zero-based.
    """

    if value is None:
        return False

    if isinstance(value, bool):
        return False

    try:
        return int(value) >= 0
    except (TypeError, ValueError):
        return False


def is_numeric_value(value):
    """Check whether a financial value is numeric."""

    if value is None or isinstance(value, bool):
        return False

    try:
        float(value)
        return True
    except (TypeError, ValueError):
        return False


def calculate_percentage(numerator, denominator):
    if denominator == 0:
        return None

    return round(
        (numerator / denominator) * 100,
        2
    )


# ============================================================
# 2. EVIDENCE NORMALIZATION
# ============================================================

def normalize_research_evidence(research_record):
    """
    Convert the research record into individual evidence units.

    Financial:
        One unit per financial metric observation.

    Strategic:
        One unit per strategic evidence item.

    Anomalies:
        One unit per supporting source observation.
        An anomaly without supporting evidence is represented
        by an incomplete unit so that it is not silently ignored.
    """

    normalized = []

    evidence_items = research_record.get("evidence", [])

    if not isinstance(evidence_items, list):
        evidence_items = []

    for index, item in enumerate(evidence_items):

        if not isinstance(item, dict):
            normalized.append({
                "evidence_id": f"invalid_{index}",
                "evidence_type": "unknown",
                "source": {},
                "issues": ["Evidence record is not a dictionary."],
            })
            continue

        evidence_type = item.get("evidence_type")

        # ----------------------------------------------------
        # Financial evidence
        # ----------------------------------------------------

        if evidence_type == "financial_metric":

            normalized.append({
                "evidence_id": (
                    f"financial_{index}_"
                    f"{item.get('metric', 'unknown')}_"
                    f"{item.get('period', 'unknown')}"
                ),
                "evidence_type": "financial_metric",
                "metric": item.get("metric"),
                "value": item.get("value"),
                "period": item.get("period"),
                "validation_status": item.get(
                    "validation_status"
                ),
                "source_url": item.get("source_url"),
                "document_sha256": item.get(
                    "document_sha256"
                ),
                "page_number": item.get("pdf_page_index"),
                "printed_page_number": item.get(
                    "printed_page_number"
                ),
                "source_excerpt": item.get("source_excerpt"),
            })

        # ----------------------------------------------------
        # Strategic evidence
        # ----------------------------------------------------

        elif evidence_type == "strategic_evidence":

            excerpts = item.get("source_excerpts", [])

            if not isinstance(excerpts, list):
                excerpts = []

            normalized.append({
                "evidence_id": (
                    f"strategic_{index}_"
                    f"{item.get('category', 'unknown')}"
                ),
                "evidence_type": "strategic_evidence",
                "category": item.get("category"),
                "period": (
                    item.get("financial_year")
                    or item.get("comparison_period")
                ),
                "source_url": item.get("source_url"),
                "document_sha256": item.get(
                    "document_sha256"
                ),
                "page_number": item.get("pdf_page_number"),
                "source_excerpt": excerpts,
                "evidence_strength": item.get(
                    "evidence_strength"
                ),
            })

        # ----------------------------------------------------
        # Anomaly evidence
        # ----------------------------------------------------

        elif evidence_type == "financial_anomaly":

            supporting = item.get("evidence", [])

            if not isinstance(supporting, list):
                supporting = []

            if not supporting:
                normalized.append({
                    "evidence_id": (
                        f"anomaly_{index}_"
                        f"{item.get('finding_id', 'unknown')}"
                    ),
                    "evidence_type": "financial_anomaly",
                    "period": None,
                    "source_url": None,
                    "document_sha256": None,
                    "page_number": None,
                    "source_excerpt": None,
                    "validation_status": None,
                    "finding_title": item.get("title"),
                    "issues": [
                        "Anomaly finding has no supporting "
                        "source evidence."
                    ],
                })

            for source_index, source in enumerate(supporting):

                normalized.append({
                    "evidence_id": (
                        f"anomaly_{index}_source_{source_index}"
                    ),
                    "evidence_type": "financial_anomaly",
                    "metric": source.get("metric"),
                    "value": source.get("value"),
                    "period": source.get("period"),
                    "source_url": source.get("source_url"),
                    "document_sha256": source.get(
                        "document_sha256"
                    ),
                    "page_number": source.get(
                        "pdf_page_index"
                    ),
                    "printed_page_number": source.get(
                        "printed_page_number"
                    ),
                    "source_excerpt": source.get(
                        "source_excerpt"
                    ),
                    "validation_status": source.get(
                        "validation_status"
                    ),
                    "finding_title": item.get("title"),
                })

        else:
            normalized.append({
                "evidence_id": f"unknown_{index}",
                "evidence_type": "unknown",
                "source_url": item.get("source_url"),
                "document_sha256": item.get(
                    "document_sha256"
                ),
                "page_number": item.get("pdf_page_index"),
                "period": item.get("period"),
                "source_excerpt": item.get("source_excerpt"),
            })

    return normalized


# ============================================================
# 3. EVIDENCE VALIDITY EVALUATION
# ============================================================

def evaluate_evidence_validity(research_record, evidence_units):
    """
    Evaluate financial record validation and value completeness.

    This dimension applies to financial metric records.
    Strategic and anomaly evidence do not necessarily have
    the same validation_status field in the current schema.
    """

    financial_records = [
        item for item in evidence_units
        if item["evidence_type"] == "financial_metric"
    ]

    if not financial_records:
        return {
            "applicable": False,
            "score": None,
            "weight": DIMENSION_WEIGHTS["evidence_validity"],
            "total": 0,
            "passed": 0,
            "issues": [],
            "message": (
                "No financial metric evidence was present; "
                "this dimension is not applicable."
            ),
        }

    passed = 0
    issues = []

    for item in financial_records:

        record_passed = True

        if item.get("validation_status") != "validated":
            record_passed = False
            issues.append(
                f"{item['evidence_id']}: financial record "
                "is not marked validated."
            )

        if not is_numeric_value(item.get("value")):
            record_passed = False
            issues.append(
                f"{item['evidence_id']}: financial value "
                "is missing or non-numeric."
            )

        if not is_present(item.get("metric")):
            record_passed = False
            issues.append(
                f"{item['evidence_id']}: metric name is missing."
            )

        if record_passed:
            passed += 1

    score = calculate_percentage(
        passed,
        len(financial_records)
    )

    return {
        "applicable": True,
        "score": score,
        "weight": DIMENSION_WEIGHTS["evidence_validity"],
        "total": len(financial_records),
        "passed": passed,
        "issues": issues,
        "message": (
            "Financial records are checked against their "
            "stored validation status and numeric values."
        ),
    }


# ============================================================
# 4. SOURCE TRACEABILITY EVALUATION
# ============================================================

def evaluate_source_traceability(evidence_units):

    if not evidence_units:
        return {
            "applicable": True,
            "score": 0,
            "weight": DIMENSION_WEIGHTS["source_traceability"],
            "total": 0,
            "passed": 0,
            "issues": ["No evidence records were available."],
        }

    passed = 0
    issues = []

    for item in evidence_units:

        source_valid = (
            is_present(item.get("source_url"))
            and is_valid_sha256(
                item.get("document_sha256")
            )
        )

        if source_valid:
            passed += 1
        else:
            missing = []

            if not is_present(item.get("source_url")):
                missing.append("source URL")

            if not is_valid_sha256(
                item.get("document_sha256")
            ):
                missing.append("valid SHA256 hash")

            issues.append(
                f"{item['evidence_id']}: missing or invalid "
                + " and ".join(missing)
                + "."
            )

    return {
        "applicable": True,
        "score": calculate_percentage(
            passed,
            len(evidence_units)
        ),
        "weight": DIMENSION_WEIGHTS["source_traceability"],
        "total": len(evidence_units),
        "passed": passed,
        "issues": issues,
    }


# ============================================================
# 5. PAGE TRACEABILITY EVALUATION
# ============================================================

def evaluate_page_traceability(evidence_units):

    if not evidence_units:
        return {
            "applicable": True,
            "score": 0,
            "weight": DIMENSION_WEIGHTS["page_traceability"],
            "total": 0,
            "passed": 0,
            "issues": ["No evidence records were available."],
        }

    passed = 0
    issues = []

    for item in evidence_units:

        if is_valid_page_number(item.get("page_number")):
            passed += 1
        else:
            issues.append(
                f"{item['evidence_id']}: PDF page reference "
                "is missing or invalid."
            )

    return {
        "applicable": True,
        "score": calculate_percentage(
            passed,
            len(evidence_units)
        ),
        "weight": DIMENSION_WEIGHTS["page_traceability"],
        "total": len(evidence_units),
        "passed": passed,
        "issues": issues,
    }


# ============================================================
# 6. PERIOD ATTRIBUTION EVALUATION
# ============================================================

def evaluate_period_attribution(evidence_units):

    if not evidence_units:
        return {
            "applicable": True,
            "score": 0,
            "weight": DIMENSION_WEIGHTS["period_attribution"],
            "total": 0,
            "passed": 0,
            "issues": ["No evidence records were available."],
        }

    passed = 0
    issues = []

    for item in evidence_units:

        if is_present(item.get("period")):
            passed += 1
        else:
            issues.append(
                f"{item['evidence_id']}: financial period "
                "or comparison period is missing."
            )

    return {
        "applicable": True,
        "score": calculate_percentage(
            passed,
            len(evidence_units)
        ),
        "weight": DIMENSION_WEIGHTS["period_attribution"],
        "total": len(evidence_units),
        "passed": passed,
        "issues": issues,
    }


# ============================================================
# 7. SOURCE EXCERPT COMPLETENESS
# ============================================================

def evaluate_excerpt_completeness(evidence_units):

    if not evidence_units:
        return {
            "applicable": True,
            "score": 0,
            "weight": DIMENSION_WEIGHTS["excerpt_completeness"],
            "total": 0,
            "passed": 0,
            "issues": ["No evidence records were available."],
        }

    passed = 0
    issues = []

    for item in evidence_units:

        excerpt = item.get("source_excerpt")

        if isinstance(excerpt, list):
            excerpt_valid = any(
                is_present(value)
                for value in excerpt
            )
        else:
            excerpt_valid = is_present(excerpt)

        if excerpt_valid:
            passed += 1
        else:
            issues.append(
                f"{item['evidence_id']}: source excerpt "
                "is missing."
            )

    return {
        "applicable": True,
        "score": calculate_percentage(
            passed,
            len(evidence_units)
        ),
        "weight": DIMENSION_WEIGHTS["excerpt_completeness"],
        "total": len(evidence_units),
        "passed": passed,
        "issues": issues,
    }


# ============================================================
# 8. OVERALL QUALITY SCORE
# ============================================================

def calculate_quality_score(dimensions):
    """
    Calculate weighted score across applicable dimensions.

    If a dimension is not applicable, its weight is excluded
    and the remaining weights are proportionally normalized.
    """

    weighted_total = 0
    applicable_weight = 0

    for dimension in dimensions.values():

        if not dimension.get("applicable"):
            continue

        score = dimension.get("score")

        if score is None:
            continue

        weight = dimension["weight"]

        weighted_total += score * weight
        applicable_weight += weight

    if applicable_weight == 0:
        return 0.0

    return round(
        weighted_total / applicable_weight,
        2
    )


def classify_quality(score):

    if score >= QUALITY_THRESHOLDS["high"]:
        return "high"

    if score >= QUALITY_THRESHOLDS["acceptable"]:
        return "acceptable"

    return "needs_review"


# ============================================================
# 9. RESEARCH RECORD QUALITY EVALUATION
# ============================================================

def evaluate_research_record(research_record):
    """
    Evaluate an existing Company Lens research record.

    Does not change the original evidence or answer.
    """

    if not isinstance(research_record, dict):
        raise ValueError(
            "research_record must be a dictionary."
        )

    evidence_units = normalize_research_evidence(
        research_record
    )

    dimensions = {
        "evidence_validity": evaluate_evidence_validity(
            research_record,
            evidence_units
        ),
        "source_traceability": evaluate_source_traceability(
            evidence_units
        ),
        "page_traceability": evaluate_page_traceability(
            evidence_units
        ),
        "period_attribution": evaluate_period_attribution(
            evidence_units
        ),
        "excerpt_completeness": evaluate_excerpt_completeness(
            evidence_units
        ),
    }

    quality_score = calculate_quality_score(dimensions)
    quality_status = classify_quality(quality_score)

    issues = []

    for dimension_name, dimension in dimensions.items():
        for issue in dimension.get("issues", []):
            issues.append({
                "dimension": dimension_name,
                "issue": issue,
            })

    # --------------------------------------------------------
    # Critical conditions
    # --------------------------------------------------------

    critical_flags = []

    if not evidence_units:
        critical_flags.append(
            "Research record contains no assessable evidence."
        )

    validity = dimensions["evidence_validity"]

    if (
        validity["applicable"]
        and validity["score"] < 100
    ):
        critical_flags.append(
            "One or more financial records failed "
            "the financial validation checks."
        )

    source_dimension = dimensions["source_traceability"]

    if source_dimension["score"] < 100:
        critical_flags.append(
            "One or more evidence records lack complete "
            "source traceability."
        )

    page_dimension = dimensions["page_traceability"]

    if page_dimension["score"] < 100:
        critical_flags.append(
            "One or more evidence records lack PDF page references."
        )

    # --------------------------------------------------------
    # Evidence type counts
    # --------------------------------------------------------

    evidence_type_counts = {}

    for item in evidence_units:
        evidence_type = item["evidence_type"]

        evidence_type_counts[evidence_type] = (
            evidence_type_counts.get(evidence_type, 0) + 1
        )

    # --------------------------------------------------------
    # Result
    # --------------------------------------------------------

    return {
        "evaluator_version": EVALUATOR_VERSION,
        "evaluated_at": datetime.now(timezone.utc),
        "research_record_id": str(
            research_record.get("_id", "")
        ),
        "company_symbol": research_record.get(
            "company_symbol"
        ),
        "research_version": research_record.get(
            "research_version"
        ),
        "quality_score": quality_score,
        "quality_status": quality_status,
        "dimensions": dimensions,
        "evidence_unit_count": len(evidence_units),
        "evidence_type_counts": evidence_type_counts,
        "issue_count": len(issues),
        "issues": issues,
        "critical_flags": critical_flags,
        "limitations": [
            "This score measures evidence completeness and "
            "traceability, not the truth of the original source.",
            "A valid URL and SHA256 hash do not prove that "
            "a source excerpt was interpreted correctly.",
            "Financial period attribution checks the presence "
            "of a period label, not the correctness of the "
            "financial statement column.",
            "Strategic evidence inherits the known limitations "
            "of Strategic Change Tracker v1.3.0.",
            "The score is an internal engineering metric, "
            "not an investment rating or audit opinion.",
        ],
    }


# ============================================================
# 10. MONGODB PERSISTENCE
# ============================================================

def evaluate_latest_research_record():
    """
    Evaluate the most recently stored research record
    and save the evaluation within that same record.
    """

    client, db = connect_to_mongodb()

    try:
        research_record = db["research_queries"].find_one(
            {},
            sort=[("created_at", -1)]
        )

        if not research_record:
            print("No research records found in MongoDB.")
            return None

        evaluation = evaluate_research_record(
            research_record
        )

        result = db["research_queries"].update_one(
            {"_id": research_record["_id"]},
            {
                "$set": {
                    "quality_evaluation": evaluation,
                    "quality_evaluated_at": (
                        evaluation["evaluated_at"]
                    ),
                }
            }
        )

        if result.matched_count != 1:
            raise RuntimeError(
                "Could not locate the research record "
                "for quality evaluation persistence."
            )

        print_evaluation_report(evaluation)

        print(
            "\nQuality evaluation saved to MongoDB."
        )

        print(
            "Research record ID:",
            research_record["_id"]
        )

        return evaluation

    finally:
        client.close()


# ============================================================
# 11. REPORT DISPLAY
# ============================================================

def print_evaluation_report(evaluation):

    print("\n" + "=" * 65)
    print("COMPANY LENS - RESEARCH QUALITY EVALUATION")
    print("=" * 65)

    print(
        "Evaluator version:",
        evaluation["evaluator_version"]
    )

    print(
        "Company:",
        evaluation.get("company_symbol")
    )

    print(
        "Research version:",
        evaluation.get("research_version")
    )

    print(
        "Evidence units:",
        evaluation["evidence_unit_count"]
    )

    print(
        "Evidence types:",
        evaluation["evidence_type_counts"]
    )

    print("\nQUALITY SCORE")

    print(
        f"{evaluation['quality_score']}/100"
    )

    print(
        "Quality status:",
        evaluation["quality_status"].upper()
    )

    print("\nDIMENSION SCORES")

    for name, dimension in evaluation["dimensions"].items():

        if not dimension["applicable"]:
            print(f"{name}: NOT APPLICABLE")
            continue

        print(
            f"{name}: "
            f"{dimension['score']}% "
            f"({dimension['passed']}/{dimension['total']}) "
            f"| Weight: {dimension['weight']}%"
        )

    print("\nISSUES")

    if not evaluation["issues"]:
        print("No issues detected.")

    else:
        for index, issue in enumerate(
            evaluation["issues"],
            start=1
        ):
            print(
                f"{index}. [{issue['dimension']}] "
                f"{issue['issue']}"
            )

    print("\nCRITICAL FLAGS")

    if not evaluation["critical_flags"]:
        print("No critical flags.")

    else:
        for index, flag in enumerate(
            evaluation["critical_flags"],
            start=1
        ):
            print(f"{index}. {flag}")

    print("\nLIMITATIONS")

    for limitation in evaluation["limitations"]:
        print("-", limitation)

    print("\n" + "=" * 65)
    print("QUALITY EVALUATION COMPLETED")
    print("=" * 65)


# ============================================================
# 12. COMMAND-LINE ENTRY POINT
# ============================================================

if __name__ == "__main__":

    print("\nCOMPANY LENS - RESEARCH QUALITY EVALUATOR")
    print("Evaluator Version:", EVALUATOR_VERSION)

    evaluate_latest_research_record()
