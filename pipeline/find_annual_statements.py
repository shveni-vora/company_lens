
import pymupdf

from database.mongodb import connect_to_mongodb


FILING_TITLE = "Annual Report for the year 2025-2026"


def main():
    client, db = connect_to_mongodb()

    try:
        filing = db.filings.find_one({
            "company_symbol": "RELIANCE",
            "filing_title": FILING_TITLE
        })

        if not filing:
            print("Annual report not found.")
            return

        pdf = pymupdf.open(filing["local_path"])

        print("PDF PAGES:", len(pdf))
        print("\nPAGES CONTAINING THE EXACT STATEMENT HEADING")
        print("=" * 80)

        for page_number, page in enumerate(pdf):
            text = page.get_text("text")
            normalized = " ".join(text.lower().split())

            if (
                "consolidated statement of profit and loss" in normalized
                or "statement of profit and loss" in normalized
            ):
                print(f"\nPDF PAGE INDEX: {page_number}")
                print("PAGE SIZE:", page.rect)
                print(text[:1800])

        pdf.close()

    finally:
        client.close()


if __name__ == "__main__":
    main()
