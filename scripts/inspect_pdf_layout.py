
import fitz

from database.mongodb import connect_to_mongodb


DOCUMENTS = {
    "FY 2023-2024": {
        "sha256": "d8e3739d2e06f09b83a192e00cefda0113b5da778483e31018cb35429e72eafe",
        "pages": [12],
    },
    "FY 2024-2025": {
        "sha256": "bb541a68a0440fd4e27527afbb79f9a0e7584ae430fe9af244700709cacc0769",
        "pages": [18],
    },
    "FY 2025-2026": {
        "sha256": "ed8affb5e7d2da16e19ed925be925b04a8ee581038ff75ada1a5d0cb7309c1e0",
        "pages": [4, 19, 20, 22],
    },
}


def inspect_half(page, page_number, half_name, clip):
    blocks = page.get_text("blocks", clip=clip, sort=True)

    print(f"\n--- {half_name} HALF | PDF PAGE {page_number} ---")
    print(f"Blocks found: {len(blocks)}")

    for index, block in enumerate(blocks[:15], start=1):
        x0, y0, x1, y1 = block[:4]
        block_text = block[4].strip()

        if not block_text:
            continue

        print(
            f"\nBLOCK {index} "
            f"[x={x0:.1f}, y={y0:.1f}, "
            f"width={x1-x0:.1f}, height={y1-y0:.1f}]"
        )

        print(block_text[:900])

    if len(blocks) > 15:
        print("\n[Only first 15 blocks displayed]")


def main():
    client, db = connect_to_mongodb()

    try:
        filings = db["filings"]

        print("\n========== PDF LAYOUT INSPECTION ==========")

        for financial_year, details in DOCUMENTS.items():
            filing = filings.find_one(
                {"sha256": details["sha256"]},
                {"_id": 0, "local_path": 1, "filing_title": 1},
            )

            if not filing or not filing.get("local_path"):
                print(f"\nFILE NOT FOUND IN FILINGS: {financial_year}")
                continue

            file_path = filing["local_path"]

            print("\n" + "=" * 90)
            print(financial_year)
            print(f"FILE: {file_path}")
            print("=" * 90)

            try:
                pdf = fitz.open(file_path)

                for page_number in details["pages"]:
                    page = pdf[page_number - 1]
                    rect = page.rect
                    midpoint = rect.width / 2

                    print("\n" + "#" * 80)
                    print(
                        f"PDF PAGE {page_number} | "
                        f"SIZE: {rect.width:.1f} x {rect.height:.1f}"
                    )
                    print("#" * 80)

                    left_half = fitz.Rect(
                        0, 0, midpoint, rect.height
                    )
                    right_half = fitz.Rect(
                        midpoint, 0, rect.width, rect.height
                    )

                    inspect_half(
                        page, page_number, "LEFT", left_half
                    )
                    inspect_half(
                        page, page_number, "RIGHT", right_half
                    )

                pdf.close()

            except Exception as error:
                print(f"PDF INSPECTION ERROR: {error}")

        print("\n========== LAYOUT INSPECTION COMPLETED ==========")

    finally:
        client.close()


if __name__ == "__main__":
    main()
