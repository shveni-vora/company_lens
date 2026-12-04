
from database.mongodb import connect_to_mongodb


DOCUMENTS = {
    "FY 2023-2024": {
        "sha256": "d8e3739d2e06f09b83a192e00cefda0113b5da778483e31018cb35429e72eafe",
        "pages": [12, 29],
    },
    "FY 2024-2025": {
        "sha256": "bb541a68a0440fd4e27527afbb79f9a0e7584ae430fe9af244700709cacc0769",
        "pages": [18, 21],
    },
    "FY 2025-2026": {
        "sha256": "ed8affb5e7d2da16e19ed925be925b04a8ee581038ff75ada1a5d0cb7309c1e0",
        "pages": [4, 19, 20, 21, 22],
    },
}


def main():
    client, db = connect_to_mongodb()

    try:
        collection = db["document_pages"]

        print("\n========== ORIGINAL STRATEGIC SOURCE PAGES ==========")

        for financial_year, details in DOCUMENTS.items():
            print("\n" + "=" * 90)
            print(financial_year)
            print("=" * 90)

            for page_number in details["pages"]:
                record = collection.find_one(
                    {
                        "document_sha256": details["sha256"],
                        "page_number": page_number,
                    },
                    {
                        "_id": 0,
                        "page_number": 1,
                        "character_count": 1,
                        "has_text": 1,
                        "page_text": 1,
                    },
                )

                print("\n" + "-" * 80)
                print(f"PDF PAGE: {page_number}")
                print("-" * 80)

                if not record:
                    print("PAGE RECORD NOT FOUND")
                    continue

                print(f"Characters: {record.get('character_count', 0)}")
                print(f"Has text: {record.get('has_text', False)}")
                print("\nEXTRACTED PAGE TEXT:\n")

                page_text = record.get("page_text", "")
                print(page_text[:8000] if page_text else "[NO TEXT]")

                if len(page_text) > 8000:
                    print("\n[OUTPUT TRUNCATED AT 8,000 CHARACTERS]")

        print("\n========== SOURCE PAGE INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
