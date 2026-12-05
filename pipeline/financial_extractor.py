
import re
from datetime import datetime, timezone
from pathlib import Path

import pymupdf

from database.mongodb import connect_to_mongodb


# ============================================================
# CONFIGURATION
# ============================================================

COMPANY_SYMBOL = "RELIANCE"
FILING_TITLE = "Annual Report for the year 2025-2026"

# Zero-based PDF page index.
TARGET_PAGE = 100

# Verified horizontal coordinate boundaries.
LEFT_TABLE_END = 600
RIGHT_TABLE_START = 600

LEFT_VALUE_X = 420
RIGHT_VALUE_X = 1025

PDF_PAGE_WIDTH_MIN = 1100

NUMBER_PATTERN = re.compile(
    r"^\(?-?\d[\d,]*(?:\.\d+)?\)?$"
)


# ============================================================
# FINANCIAL METRIC DEFINITIONS
# ============================================================

METRICS = {
    "revenue_from_operations": {
        "label": "Revenue from Operations",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "other_income": {
        "label": "Other Income",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "total_income": {
        "label": "Total Income",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "total_expenses": {
        "label": "Total Expenses",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "profit_before_share_of_associates_and_tax": {
        "label": (
            "Profit Before Share of Profit / (Loss) of "
            "Associates / Joint Ventures and Tax"
        ),
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "profit_after_tax": {
        "label": "Profit After Tax",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "share_of_profit_of_associates_and_jvs": {
        "label": (
            "Share of Profit / (Loss) of Associate "
            "and Joint Ventures"
        ),
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "profit_for_the_year": {
        "label": "Profit for the year",
        "side": "left",
        "value_x": LEFT_VALUE_X,
        "printed_page": "198",
        "unit": "INR crore",
    },

    "profit_attributable_to_owners": {
        "label": "Owners of the Company",
        "side": "right",
        "value_x": RIGHT_VALUE_X,
        "printed_page": "199",
        "unit": "INR crore",
    },

    "profit_attributable_to_nci": {
        "label": "Non-Controlling Interest",
        "side": "right",
        "value_x": RIGHT_VALUE_X,
        "printed_page": "199",
        "unit": "INR crore",
    },

    "basic_eps": {
        "label": "Basic (in I)",
        "side": "right",
        "value_x": RIGHT_VALUE_X,
        "printed_page": "199",
        "unit": "INR/share",
    },

    "diluted_eps": {
        "label": "Diluted (in I)",
        "side": "right",
        "value_x": RIGHT_VALUE_X,
        "printed_page": "199",
        "unit": "INR/share",
    },
}


# ============================================================
# TEXT AND NUMBER UTILITIES
# ============================================================

def normalize_text(value):
    """Normalize text for reliable label comparison."""

    return re.sub(
        r"[^a-z0-9]",
        "",
        value.lower()
    )


def convert_to_number(value):
    """Convert Indian-formatted financial values into numbers."""

    value = value.replace(",", "").strip()

    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]

    number = float(value)

    if number.is_integer():
        return int(number)

    return number


# ============================================================
# PDF WORD EXTRACTION
# ============================================================

def group_words_into_rows(page):
    """
    Extract words and group them by approximate vertical position.

    PyMuPDF word structure:
    x0, y0, x1, y1, word, block, line, word_no
    """

    words = page.get_text("words")

    rows = {}

    for word in words:

        x0, y0 = word[0], word[1]
        token = word[4]

        # Group words with approximately equal vertical positions.
        y_key = round(y0 / 3) * 3

        rows.setdefault(y_key, []).append({
            "x": x0,
            "text": token,
        })

    # Sort words horizontally within each row.
    for y_key in rows:

        rows[y_key].sort(
            key=lambda item: item["x"]
        )

    return rows


# ============================================================
# TABLE AND ROW IDENTIFICATION
# ============================================================

def find_metric_row(rows, label, side):
    """
    Find a financial metric label in the appropriate table.

    The left and right printed pages are searched separately.
    """

    normalized_label = normalize_text(label)

    for y_key in sorted(rows):

        row_words = rows[y_key]

        if side == "left":

            label_words = [
                word["text"]
                for word in row_words
                if word["x"] < LEFT_VALUE_X
            ]

        else:

            label_words = [
                word["text"]
                for word in row_words
                if RIGHT_TABLE_START <= word["x"] < RIGHT_VALUE_X
            ]

        row_label = normalize_text(
            " ".join(label_words)
        )

        if normalized_label in row_label:

            return y_key, row_words

    return None, None


# ============================================================
# FINANCIAL VALUE EXTRACTION
# ============================================================

def extract_row_values(row_words, value_x, side):
    """
    Extract the two annual values from a selected table row.

    Left table:
        FY 2025-26 value around x=436-460
        FY 2024-25 value around x=508-530

    Right table:
        FY 2025-26 value around x=1040-1055
        FY 2024-25 value around x=1110-1130
    """

    values = []

    for word in row_words:

        x = word["x"]

        if side == "left":

            if not (value_x <= x < LEFT_TABLE_END):
                continue

        else:

            if not (value_x <= x < 1190):
                continue

        token = word["text"].strip()

        if NUMBER_PATTERN.fullmatch(token):

            values.append(
                convert_to_number(token)
            )

    # Every metric must have exactly two annual values.
    if len(values) != 2:
        return None

    return {
        "2025-26": values[0],
        "2024-25": values[1],
    }


# ============================================================
# SOURCE EVIDENCE EXTRACTION
# ============================================================

def create_source_excerpt(row_words, side):
    """
    Build a source excerpt using only the relevant printed page.
    """

    if side == "left":

        selected_words = [
            word
            for word in row_words
            if word["x"] < LEFT_TABLE_END
        ]

    else:

        selected_words = [
            word
            for word in row_words
            if word["x"] >= RIGHT_TABLE_START
        ]

    return " ".join(
        word["text"]
        for word in selected_words
    )


# ============================================================
# DATABASE INDEXES
# ============================================================

def create_database_indexes(db):
    """Create unique indexes to support idempotent extraction."""

    db.financial_data.create_index(
        [
            ("company_symbol", 1),
            ("document_sha256", 1),
            ("page_number", 1),
            ("metric", 1),
            ("period_label", 1),
            ("consolidation", 1),
        ],
        unique=True,
        name="unique_financial_evidence",
    )

    db.extracted_evidence.create_index(
        [
            ("document_sha256", 1),
            ("page_number", 1),
            ("metric", 1),
            ("period_label", 1),
        ],
        unique=True,
        name="unique_metric_evidence",
    )


# ============================================================
# SAVE FINANCIAL RECORDS
# ============================================================

def save_financial_records(
    db,
    filing,
    metric,
    values,
    config,
    source_excerpt,
):
    """
    Save financial values and corresponding source evidence.

    Existing records are updated using upsert.
    """

    extracted_at = datetime.now(timezone.utc)

    for period, value in values.items():

        financial_record = {
            "company_symbol": COMPANY_SYMBOL,
            "metric": metric,
            "metric_value": value,
            "unit": config["unit"],
            "period_type": "financial_year",
            "period_label": period,
            "consolidation": "consolidated",
            "section_type": (
                "audited_statement_of_profit_and_loss"
            ),
            "document_title": FILING_TITLE,
            "document_url": filing["document_url"],
            "document_sha256": filing["sha256"],
            "page_number": TARGET_PAGE,
            "printed_page_number": config["printed_page"],
            "source_excerpt": source_excerpt,
            "extraction_method": "pymupdf_coordinate_rows",
            "validation_status": "pending",
            "extracted_at": extracted_at,
        }

        db.financial_data.update_one(
            {
                "company_symbol": COMPANY_SYMBOL,
                "document_sha256": filing["sha256"],
                "page_number": TARGET_PAGE,
                "metric": metric,
                "period_label": period,
                "consolidation": "consolidated",
            },
            {
                "$set": financial_record,
                "$setOnInsert": {
                    "created_at": extracted_at
                },
            },
            upsert=True,
        )

        evidence_record = {
            "company_symbol": COMPANY_SYMBOL,
            "metric": metric,
            "metric_value": value,
            "unit": config["unit"],
            "period_label": period,
            "consolidation": "consolidated",
            "section_type": (
                "audited_statement_of_profit_and_loss"
            ),
            "source_url": filing["document_url"],
            "document_sha256": filing["sha256"],
            "page_number": TARGET_PAGE,
            "printed_page_number": config["printed_page"],
            "source_excerpt": source_excerpt,
            "extraction_method": "pymupdf_coordinate_rows",
            "validation_status": "pending",
            "extracted_at": extracted_at,
        }

        db.extracted_evidence.update_one(
            {
                "document_sha256": filing["sha256"],
                "page_number": TARGET_PAGE,
                "metric": metric,
                "period_label": period,
            },
            {
                "$set": evidence_record,
                "$setOnInsert": {
                    "created_at": extracted_at
                },
            },
            upsert=True,
        )


# ============================================================
# SUPERSEDE INCORRECT PREVIOUS RECORDS
# ============================================================

def supersede_old_records(db, document_sha256):
    """
    Preserve earlier page-101 extraction history.

    Only records created by the old regex extractor and still
    pending validation are marked as superseded.
    """

    old_filter = {
        "document_sha256": document_sha256,
        "page_number": 101,
        "metric": {
            "$in": list(METRICS.keys())
        },
        "extraction_method": "deterministic_regex",
        "validation_status": "pending",
    }

    update = {
        "$set": {
            "validation_status": "superseded",
            "superseded_by_page_number": TARGET_PAGE,
            "superseded_at": datetime.now(timezone.utc),
        }
    }

    financial_result = db.financial_data.update_many(
        old_filter,
        update,
    )

    evidence_result = db.extracted_evidence.update_many(
        old_filter,
        update,
    )

    print(
        "\nOLD RECORD CLEANUP"
    )

    print(
        "Financial records superseded:",
        financial_result.modified_count,
    )

    print(
        "Evidence records superseded:",
        evidence_result.modified_count,
    )


# ============================================================
# MAIN EXTRACTION WORKFLOW
# ============================================================

def main():
    """Run the generalized PDF-text candidate extractor for the project cohort."""
    from pipeline.generalized_financial_extractor import main as generalized_main
    generalized_main()


if __name__ == "__main__":
    main()
