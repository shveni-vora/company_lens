
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import fitz
from pymongo import UpdateOne

from database.mongodb import connect_to_mongodb


COMPANY_SYMBOL = "RELIANCE"

BASE_DIR = Path(__file__).resolve().parent.parent

PROCESSED_DIR = (
    BASE_DIR / "data" / "processed" / COMPANY_SYMBOL
)


def validate_persisted_page_numbers(page_numbers, expected_page_count):
    """Require a complete, contiguous 1-based persisted page archive."""
    actual = sorted(
        int(number)
        for number in page_numbers
        if number is not None
    )
    expected = list(range(1, int(expected_page_count) + 1))
    if actual != expected:
        raise RuntimeError(
            "Persisted PDF page archive is incomplete or non-contiguous: "
            f"expected {len(expected)} pages, found {len(actual)}."
        )
    return len(actual)


def extract_pdf_pages(pdf_path):
    """Extract text from every page of a PDF."""

    extracted_pages = []

    with fitz.open(pdf_path) as document:

        if document.needs_pass:
            raise ValueError("PDF is password protected.")

        if document.page_count == 0:
            raise ValueError("PDF contains no pages.")

        page_count = document.page_count

        for page_index, page in enumerate(document):

            page_number = page_index + 1

            text = page.get_text(
                "text",
                sort=True
            )

            extracted_pages.append({
                "page_number": page_number,
                "text": text,
                "character_count": len(text.strip()),
                "has_text": bool(text.strip()),
                "width": page.rect.width,
                "height": page.rect.height
            })

    return extracted_pages, page_count


def save_extracted_pages(db, filing, pages, page_count):
    """Store page-level extracted text in MongoDB."""

    document_hash = filing["sha256"]
    extracted_at = datetime.now(timezone.utc)

    operations = []

    for page in pages:

        page_record = {
            "company_symbol": COMPANY_SYMBOL,
            "document_url": filing["document_url"],
            "document_sha256": document_hash,
            "page_number": page["page_number"],
            "page_text": page["text"],
            "character_count": page["character_count"],
            "has_text": page["has_text"],
            "page_width": page["width"],
            "page_height": page["height"],
            "extraction_engine": "PyMuPDF",
            "extracted_at": extracted_at
        }

        operations.append(
            UpdateOne(
                {
                    "document_sha256": document_hash,
                    "page_number": page["page_number"]
                },
                {"$set": page_record},
                upsert=True
            )
        )

    if operations:
        db.document_pages.bulk_write(
            operations,
            ordered=False
        )

    persisted_page_numbers = db.document_pages.distinct(
        "page_number",
        {
            "company_symbol": COMPANY_SYMBOL,
            "document_sha256": document_hash,
        },
    )
    persisted_page_count = validate_persisted_page_numbers(
        persisted_page_numbers,
        page_count,
    )

    text_pages = sum(
        1 for page in pages if page["has_text"]
    )

    empty_pages = page_count - text_pages

    # Save a readable local text copy with page boundaries
    PROCESSED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    text_file = PROCESSED_DIR / (
        f"{document_hash}.txt"
    )

    with open(text_file, "w", encoding="utf-8") as output:

        for page in pages:
            output.write(
                f"\n\n===== PAGE {page['page_number']} =====\n\n"
            )
            output.write(page["text"])

    return {
        "page_count": page_count,
        "persisted_page_count": persisted_page_count,
        "text_page_count": text_pages,
        "empty_page_count": empty_pages,
        "text_file_path": str(text_file.resolve()),
        "extracted_at": extracted_at
    }


def run_extraction_pipeline():

    print("Starting PDF extraction pipeline...")

    client, db = connect_to_mongodb()

    try:
        # Create page-level storage collection and index
        db.create_collection("document_pages") if (
            "document_pages" not in db.list_collection_names()
        ) else None

        db.document_pages.create_index(
            [
                ("document_sha256", 1),
                ("page_number", 1)
            ],
            unique=True
        )

        filings = list(
            db.filings.find({
                "company_symbol": COMPANY_SYMBOL,
                "document_status": "downloaded"
            })
        )

        print(f"Downloaded documents found: {len(filings)}")

        processed = 0
        skipped = 0
        failed = 0
        total_pages = 0
        total_text_pages = 0
        total_empty_pages = 0

        for filing in filings:

            pdf_path = Path(filing["local_path"])
            document_hash = filing.get("sha256")

            if not pdf_path.is_file():
                print(f"\nMISSING FILE: {pdf_path}")
                failed += 1
                continue

            if not document_hash:
                print(f"\nMISSING HASH: {pdf_path.name}")
                failed += 1
                continue

            # Confirm the file still matches its stored hash
            current_hash = hashlib.sha256(
                pdf_path.read_bytes()
            ).hexdigest()

            if current_hash != document_hash:
                print(f"\nHASH MISMATCH: {pdf_path.name}")
                failed += 1
                continue

            stored_page_numbers = db.document_pages.distinct(
                "page_number",
                {
                    "company_symbol": COMPANY_SYMBOL,
                    "document_sha256": document_hash,
                },
            )
            stored_page_count = len(stored_page_numbers)
            expected_page_count = filing.get("page_count")
            stored_archive_valid = False
            if expected_page_count is not None and stored_page_count > 0:
                try:
                    validate_persisted_page_numbers(
                        stored_page_numbers,
                        expected_page_count,
                    )
                    stored_archive_valid = True
                except RuntimeError:
                    stored_archive_valid = False

            if (
                filing.get("extraction_sha256") == document_hash
                and filing.get("extraction_status") in ("completed", "needs_ocr")
                and stored_archive_valid
            ):
                print(f"SKIPPED: {filing['filing_title']}")
                skipped += 1
                continue

            print(f"\nExtracting: {filing['filing_title']}")

            try:
                pages, page_count = extract_pdf_pages(
                    pdf_path
                )

                result = save_extracted_pages(
                    db,
                    filing,
                    pages,
                    page_count
                )

                status = (
                    "completed"
                    if result["text_page_count"] > 0
                    else "needs_ocr"
                )

                db.filings.update_one(
                    {"_id": filing["_id"]},
                    {
                        "$set": {
                            "extraction_status": status,
                            "extraction_sha256": document_hash,
                            "extraction_engine": "PyMuPDF",
                            **result
                        }
                    }
                )

                print(f"Pages extracted: {page_count}")
                print(f"Pages containing text: {result['text_page_count']}")
                print(f"Pages without text: {result['empty_page_count']}")
                print(f"Extraction status: {status}")

                processed += 1
                total_pages += page_count
                total_text_pages += result["text_page_count"]
                total_empty_pages += result["empty_page_count"]

            except Exception as error:

                db.filings.update_one(
                    {"_id": filing["_id"]},
                    {
                        "$set": {
                            "extraction_status": "failed",
                            "extraction_error": str(error)
                        }
                    }
                )

                print(f"EXTRACTION FAILED: {error}")
                failed += 1

        print("\n========== EXTRACTION REPORT ==========")
        print(f"Documents found: {len(filings)}")
        print(f"Documents extracted: {processed}")
        print(f"Documents skipped: {skipped}")
        print(f"Documents failed: {failed}")
        print(f"Total pages extracted: {total_pages}")
        print(f"Pages containing text: {total_text_pages}")
        print(f"Pages without text: {total_empty_pages}")

        print("\nPDF extraction pipeline completed.")

    finally:
        client.close()


if __name__ == "__main__":
    run_extraction_pipeline()
