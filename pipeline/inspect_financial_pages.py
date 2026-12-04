
from database.mongodb import connect_to_mongodb

COMPANY_SYMBOL = "RELIANCE"

TARGETS = [
    {
        "title": "Oct 30, 2026 Financial performance for the quarter ended 30 Sep, 2026",
        "page_number": 23,
    },
    {
        "title": "Annual Report for the year 2025-2026",
        "page_number": 59,
    },
    {
    "title": "Annual Report for the year 2025-2026",
    "page_number": 41,
},
]


def main():
    client, db = connect_to_mongodb()

    try:
        for target in TARGETS:
            filing = db.filings.find_one({
                "company_symbol": COMPANY_SYMBOL,
                "filing_title": target["title"]
            })

            if not filing:
                print("FILING NOT FOUND:", target["title"])
                continue

            page = db.document_pages.find_one({
                "document_sha256": filing["sha256"],
                "page_number": target["page_number"]
            })

            print("\n" + "=" * 85)
            print("DOCUMENT:", target["title"])
            print("PAGE:", target["page_number"])
            print("=" * 85)

            if not page:
                print("PAGE NOT FOUND")
                continue

            print(page.get("page_text", ""))

    finally:
        client.close()


if __name__ == "__main__":
    main()
