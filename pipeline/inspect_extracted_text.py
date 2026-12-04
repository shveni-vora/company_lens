
import re

from database.mongodb import connect_to_mongodb

COMPANY_SYMBOL = "RELIANCE"

TARGET_DOCUMENTS = [
    "Annual Report for the year 2025-2026",
    "Oct 30, 2026 Financial performance for the quarter ended 30 Sep, 2026",
]

KEYWORDS = [
    "revenue from operations",
    "profit before tax",
    "profit after tax",
    "total assets",
    "total liabilities",
    "earnings per share",
    "consolidated statement",
]


def inspect_document(db, title):
    filing = db.filings.find_one({
        "company_symbol": COMPANY_SYMBOL,
        "filing_title": title
    })

    if not filing:
        print(f"\nDOCUMENT NOT FOUND: {title}")
        return

    document_hash = filing.get("sha256")

    print("\n" + "=" * 75)
    print("DOCUMENT:", title)
    print("=" * 75)

    pages = db.document_pages.find({
        "document_sha256": document_hash
    }).sort("page_number", 1)

    matches = 0

    for page in pages:
        page_text = page.get("page_text", "")
        text_lower = page_text.lower()

        matched = [
            keyword for keyword in KEYWORDS
            if keyword in text_lower
        ]

        if not matched:
            continue

        matches += 1

        print(f"\nPAGE NUMBER: {page['page_number']}")
        print("MATCHED TERMS:", ", ".join(matched))

        for keyword in matched[:2]:
            position = text_lower.find(keyword)
            start = max(0, position - 200)
            end = min(len(page_text), position + 700)

            excerpt = re.sub(
                r"\s+",
                " ",
                page_text[start:end]
            )

            print(f"\nEXCERPT ({keyword}):")
            print(excerpt)

        if matches >= 8:
            break

    print(f"\nMatching pages displayed: {matches}")


def main():
    client, db = connect_to_mongodb()

    try:
        for title in TARGET_DOCUMENTS:
            inspect_document(db, title)
    finally:
        client.close()


if __name__ == "__main__":
    main()
