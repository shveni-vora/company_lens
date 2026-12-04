
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb


# ============================================================
# CONFIGURATION
# ============================================================

COMPANY_SYMBOL = "RELIANCE"

FILING_TITLE = "Annual Report for the year 2025-2026"

TARGET_PAGE = 100

CONSOLIDATION = "consolidated"

EXPECTED_METRICS = [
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

PERIODS = ["2025-26", "2024-25"]

TOLERANCE = 0.01


# ============================================================
# BASIC VALIDATION UTILITIES
# ============================================================

def values_match(actual, expected):
    """Compare two numeric values within an allowed tolerance."""

    try:
        return abs(float(actual) - float(expected)) <= TOLERANCE

    except (TypeError, ValueError):
        return False


def check_relationship(name, actual, expected):
    """Return a structured result for an accounting check."""

    passed = values_match(actual, expected)

    return {
        "check": name,
        "actual": actual,
        "expected": expected,
        "passed": passed,
    }


# ============================================================
# LOAD FINANCIAL RECORDS
# ============================================================

def load_financial_records(db, document_sha256, period):
    """
    Load financial records for one company, document and period.
    """

    query = {
        "company_symbol": COMPANY_SYMBOL,
        "document_sha256": document_sha256,
        "page_number": TARGET_PAGE,
        "period_label": period,
        "consolidation": CONSOLIDATION,
        "extraction_method": "pymupdf_coordinate_rows",
    }

    records = list(
        db.financial_data.find(query)
    )

    return {
        record["metric"]: record
        for record in records
    }


# ============================================================
# ACCOUNTING RELATIONSHIP CHECKS
# ============================================================

def validate_accounting_relationships(records):
    """
    Validate the four accounting relationships.

    All calculations are performed separately for each
    financial year.
    """

    checks = []

    required_relationship_metrics = [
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
    ]

    missing = [
        metric
        for metric in required_relationship_metrics
        if metric not in records
    ]

    if missing:

        return {
            "passed": False,
            "checks": checks,
            "missing_metrics": missing,
        }

    def value(metric):
        return records[metric]["metric_value"]

    # --------------------------------------------------------
    # Check 1: Revenue + Other Income = Total Income
    # --------------------------------------------------------

    expected_total_income = (
        value("revenue_from_operations")
        + value("other_income")
    )

    checks.append(
        check_relationship(
            "total_income",
            value("total_income"),
            expected_total_income,
        )
    )

    # --------------------------------------------------------
    # Check 2: Total Income - Total Expenses = PBT
    # --------------------------------------------------------

    expected_pbt = (
        value("total_income")
        - value("total_expenses")
    )

    checks.append(
        check_relationship(
            "profit_before_tax",
            value("profit_before_share_of_associates_and_tax"),
            expected_pbt,
        )
    )

    # --------------------------------------------------------
    # Check 3: PAT + Associates = Profit for the Year
    # --------------------------------------------------------

    expected_profit_for_year = (
        value("profit_after_tax")
        + value("share_of_profit_of_associates_and_jvs")
    )

    checks.append(
        check_relationship(
            "profit_for_the_year",
            value("profit_for_the_year"),
            expected_profit_for_year,
        )
    )

    # --------------------------------------------------------
    # Check 4: Owners + NCI = Profit for the Year
    # --------------------------------------------------------

    expected_attribution = (
        value("profit_attributable_to_owners")
        + value("profit_attributable_to_nci")
    )

    checks.append(
        check_relationship(
            "profit_attribution",
            expected_attribution,
            value("profit_for_the_year"),
        )
    )

    all_passed = all(
        check["passed"]
        for check in checks
    )

    return {
        "passed": all_passed,
        "checks": checks,
        "missing_metrics": [],
    }


# ============================================================
# SOURCE EVIDENCE VALIDATION
# ============================================================

def validate_source_evidence(
    db,
    document_sha256,
    records,
    period,
):
    """
    Verify that each financial record has matching evidence.

    Matching includes:
    - Document hash
    - PDF page
    - Metric
    - Financial period
    - Extracted value
    - Source URL
    - Source excerpt
    """

    results = {}

    for metric in EXPECTED_METRICS:

        financial_record = records.get(metric)

        if not financial_record:

            results[metric] = {
                "passed": False,
                "reason": "Financial record missing",
            }

            continue

        evidence = db.extracted_evidence.find_one({
            "document_sha256": document_sha256,
            "page_number": TARGET_PAGE,
            "metric": metric,
            "period_label": period,
            "consolidation": CONSOLIDATION,
            "extraction_method": "pymupdf_coordinate_rows",
        })

        if not evidence:

            results[metric] = {
                "passed": False,
                "reason": "Matching evidence record not found",
            }

            continue

        financial_value = financial_record.get(
            "metric_value"
        )

        evidence_value = evidence.get(
            "metric_value"
        )

        same_value = values_match(
            financial_value,
            evidence_value,
        )

        same_hash = (
            financial_record.get("document_sha256")
            == evidence.get("document_sha256")
        )

        same_page = (
            financial_record.get("page_number")
            == evidence.get("page_number")
        )

        same_url = (
            financial_record.get("document_url")
            == evidence.get("source_url")
        )

        has_excerpt = bool(
            financial_record.get("source_excerpt")
            and evidence.get("source_excerpt")
        )

        excerpt_matches = (
            financial_record.get("source_excerpt")
            == evidence.get("source_excerpt")
        )

        passed = all([
            same_value,
            same_hash,
            same_page,
            same_url,
            has_excerpt,
            excerpt_matches,
        ])

        results[metric] = {
            "passed": passed,
            "reason": (
                "Evidence verified"
                if passed
                else "Evidence consistency check failed"
            ),
            "same_value": same_value,
            "same_hash": same_hash,
            "same_page": same_page,
            "same_url": same_url,
            "has_excerpt": has_excerpt,
            "excerpt_matches": excerpt_matches,
        }

    return results


# ============================================================
# UPDATE VALIDATION STATUS
# ============================================================

def update_validation_status(
    db,
    document_sha256,
    period,
    records,
    accounting_result,
    evidence_results,
):
    """
    Update financial_data and extracted_evidence.

    A period passes only when:
    - All expected financial metrics exist.
    - All accounting relationships pass.
    - All source evidence checks pass.
    """

    timestamp = datetime.now(timezone.utc)

    all_metrics_present = all(
        metric in records
        for metric in EXPECTED_METRICS
    )

    all_evidence_passed = all(
        result["passed"]
        for result in evidence_results.values()
    )

    period_passed = all([
        all_metrics_present,
        accounting_result["passed"],
        all_evidence_passed,
    ])

    final_status = (
        "validated"
        if period_passed
        else "failed"
    )

    validation_report = {
        "validation_status": final_status,
        "accounting_checks": accounting_result["checks"],
        "accounting_checks_passed": accounting_result["passed"],
        "missing_metrics": accounting_result["missing_metrics"],
        "evidence_checks": evidence_results,
        "evidence_checks_passed": all_evidence_passed,
        "validated_at": timestamp,
    }

    for metric in EXPECTED_METRICS:

        record = records.get(metric)

        if not record:
            continue

        record_query = {
            "company_symbol": COMPANY_SYMBOL,
            "document_sha256": document_sha256,
            "page_number": TARGET_PAGE,
            "metric": metric,
            "period_label": period,
            "consolidation": CONSOLIDATION,
        }

        db.financial_data.update_one(
            record_query,
            {
                "$set": {
                    "validation_status": final_status,
                    "validation_report": validation_report,
                    "validated_at": timestamp,
                }
            },
        )

        evidence_query = {
            "document_sha256": document_sha256,
            "page_number": TARGET_PAGE,
            "metric": metric,
            "period_label": period,
            "consolidation": CONSOLIDATION,
        }

        evidence_status = (
            "validated"
            if evidence_results.get(
                metric,
                {},
            ).get("passed", False)
            else "failed"
        )

        db.extracted_evidence.update_one(
            evidence_query,
            {
                "$set": {
                    "validation_status": evidence_status,
                    "validation_report": validation_report,
                    "validated_at": timestamp,
                }
            },
        )

    return final_status


# ============================================================
# DISPLAY VALIDATION RESULTS
# ============================================================

def display_results(
    period,
    accounting_result,
    evidence_results,
    final_status,
):
    """Print readable validation results."""

    print("\n" + "=" * 70)
    print("VALIDATION RESULTS:", period)
    print("=" * 70)

    print("\nACCOUNTING CHECKS")

    for check in accounting_result["checks"]:

        status = (
            "PASS"
            if check["passed"]
            else "FAIL"
        )

        print(
            f"{status}: {check['check']} | "
            f"Actual: {check['actual']} | "
            f"Expected: {check['expected']}"
        )

    if accounting_result["missing_metrics"]:

        print(
            "\nMissing metrics:",
            accounting_result["missing_metrics"],
        )

    print("\nSOURCE EVIDENCE CHECKS")

    for metric, result in evidence_results.items():

        status = (
            "PASS"
            if result["passed"]
            else "FAIL"
        )

        print(
            f"{status}: {metric} | "
            f"{result['reason']}"
        )

    print("\nFINAL PERIOD STATUS:", final_status)


# ============================================================
# MAIN VALIDATION WORKFLOW
# ============================================================

def main():

    client, db = connect_to_mongodb()

    try:

        print("\nCOMPANY LENS - FINANCIAL VALIDATOR")
        print("=" * 70)

        print("Company:", COMPANY_SYMBOL)
        print("Database: Company_Lens")
        print("Target PDF page:", TARGET_PAGE)

        # ----------------------------------------------------
        # 1. Locate the original filing
        # ----------------------------------------------------

        filing = db.filings.find_one({
            "company_symbol": COMPANY_SYMBOL,
            "filing_title": FILING_TITLE,
        })

        if not filing:

            print("\nERROR: Annual report not found.")
            return

        document_sha256 = filing.get("sha256")

        if not document_sha256:

            print("\nERROR: Filing SHA256 is missing.")
            return

        # ----------------------------------------------------
        # 2. Validate each financial year independently
        # ----------------------------------------------------

        overall_results = {}

        for period in PERIODS:

            print("\nLoading records for:", period)

            records = load_financial_records(
                db,
                document_sha256,
                period,
            )

            print(
                "Financial records found:",
                len(records),
            )

            # ------------------------------------------------
            # 3. Check accounting relationships
            # ------------------------------------------------

            accounting_result = (
                validate_accounting_relationships(records)
            )

            # ------------------------------------------------
            # 4. Verify source evidence
            # ------------------------------------------------

            evidence_results = validate_source_evidence(
                db,
                document_sha256,
                records,
                period,
            )

            # ------------------------------------------------
            # 5. Update MongoDB validation status
            # ------------------------------------------------

            final_status = update_validation_status(
                db,
                document_sha256,
                period,
                records,
                accounting_result,
                evidence_results,
            )

            # ------------------------------------------------
            # 6. Display results
            # ------------------------------------------------

            display_results(
                period,
                accounting_result,
                evidence_results,
                final_status,
            )

            overall_results[period] = final_status

        # ----------------------------------------------------
        # 7. Overall summary
        # ----------------------------------------------------

        print("\n" + "=" * 70)
        print("FINAL VALIDATION SUMMARY")
        print("=" * 70)

        for period, status in overall_results.items():

            print(
                f"{period}: {status.upper()}"
            )

        all_passed = all(
            status == "validated"
            for status in overall_results.values()
        )

        if all_passed:

            print(
                "\nSUCCESS: All financial records passed validation."
            )

        else:

            print(
                "\nWARNING: Some records failed validation. "
                "Review the checks above."
            )

    except Exception as error:

        print(
            "\nVALIDATION ERROR:",
            str(error),
        )

        raise

    finally:

        client.close()


if __name__ == "__main__":
    main()
