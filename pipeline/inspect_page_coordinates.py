
import pymupdf

from database.mongodb import connect_to_mongodb


FILING_TITLE = "Annual Report for the year 2025-2026"
PAGE_NUMBER = 100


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
        page = pdf[PAGE_NUMBER]

        words = page.get_text("words")

        print("PAGE DIMENSIONS:", page.rect)
        print("\nFINANCIAL STATEMENT WORD COORDINATES")
        print("=" * 100)

        # Focus on the upper and middle statement area.
        # Group words by approximate vertical position.
        rows = {}

        for word in words:
            x0, y0, x1, y1, text = word[:5]

            if 70 <= y0 <= 650:
                row_key = round(y0 / 3) * 3
                rows.setdefault(row_key, []).append(
                    (x0, text)
                )

        for y_position in sorted(rows):
            row_words = sorted(
                rows[y_position],
                key=lambda item: item[0]
            )

            left_side = [
                f"{x:.0f}:{text}"
                for x, text in row_words
                if x < 550
            ]

            right_side = [
                f"{x:.0f}:{text}"
                for x, text in row_words
                if x >= 550
            ]

            left_text = " ".join(left_side)
            right_text = " ".join(right_side)

            if left_text.strip() or right_text.strip():
                print(f"\nY={y_position}")
                print("LEFT :", left_text)
                print("RIGHT:", right_text)

        pdf.close()

    finally:
        client.close()


if __name__ == "__main__":
    main()
