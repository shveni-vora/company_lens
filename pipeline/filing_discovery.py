
import re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from pymongo import UpdateOne

from database.mongodb import connect_to_mongodb


# Pilot configuration: Reliance Industries
COMPANY_SYMBOL = "RELIANCE"

SOURCE_PAGE = (
    "https://www.ril.com/investors/financial-reporting"
)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120 Safari/537.36"
    )
}


def classify_filing(title):
    """Identify the type of financial document."""

    text = title.lower()

    if "annual report" in text:
        return "annual_report"

    if (
        "financial performance" in text
        or "quarterly result" in text
        or "quarter ended" in text
    ):
        return "quarterly_result"

    if "financial presentation" in text:
        return "financial_presentation"

    return None


def extract_financial_period(title):
    """Extract a financial year or quarter-end date when available."""

    fy_match = re.search(
        r"(20\d{2})\s*[-–]\s*(20\d{2})",
        title
    )

    if fy_match:
        return {
            "financial_year": (
                f"FY {fy_match.group(1)}-{fy_match.group(2)}"
            ),
            "quarter_end_date": None
        }

    quarter_match = re.search(
        r"quarter ended\s+(\d{1,2}\s+[A-Za-z]{3,9},?\s+20\d{2})",
        title,
        re.IGNORECASE
    )

    if quarter_match:
        return {
            "financial_year": None,
            "quarter_end_date": quarter_match.group(1)
        }

    return {
        "financial_year": None,
        "quarter_end_date": None
    }


def discover_filings():
    """Find financial documents on the company's official website."""

    print(f"Discovering filings for {COMPANY_SYMBOL}...")
    print(f"Source: {SOURCE_PAGE}")

    response = requests.get(
        SOURCE_PAGE,
        headers=HEADERS,
        timeout=30
    )
    response.raise_for_status()

    soup = BeautifulSoup(response.text, "html.parser")

    discovered = []
    seen_urls = set()

    for anchor in soup.find_all("a", href=True):

        title = " ".join(anchor.get_text(" ", strip=True).split())

        if not title:
            continue

        filing_type = classify_filing(title)

        if not filing_type:
            continue

        document_url = urljoin(
            SOURCE_PAGE,
            anchor["href"]
        )

        parsed_url = urlparse(document_url)

        # Only accept direct PDF links in this first version
        if not parsed_url.path.lower().endswith(".pdf"):
            continue

        if document_url in seen_urls:
            continue

        seen_urls.add(document_url)

        period = extract_financial_period(title)

        discovered.append({
            "company_symbol": COMPANY_SYMBOL,
            "filing_title": title,
            "filing_type": filing_type,
            "document_url": document_url,
            "source_page": SOURCE_PAGE,
            "source_domain": parsed_url.netloc,
            "financial_year": period["financial_year"],
            "quarter_end_date": period["quarter_end_date"],
            "discovered_at": datetime.now(timezone.utc),
            "document_status": "discovered",
            "processing_status": "pending"
        })

    return discovered


def save_filings(filings):
    """Save discovered documents without creating duplicates."""

    if not filings:
        print("\nNo matching PDF filings were discovered.")
        return

    client, db = connect_to_mongodb()

    try:
        # Unique URL prevents duplicate filing records
        db.filings.create_index(
            "document_url",
            unique=True
        )

        operations = []

        for filing in filings:
            operations.append(
                UpdateOne(
                    {"document_url": filing["document_url"]},
                    {"$setOnInsert": filing},
                    upsert=True
                )
            )

        result = db.filings.bulk_write(
            operations,
            ordered=False
        )

        existing_count = (
            len(filings) - result.upserted_count
        )

        print("\n========== DISCOVERY REPORT ==========")
        print(f"Documents discovered: {len(filings)}")
        print(f"New filings registered: {result.upserted_count}")
        print(f"Already registered: {existing_count}")
        print("Filing discovery completed successfully!")

    finally:
        client.close()


def run_discovery():
    filings = discover_filings()

    print(f"\nTotal matching documents found: {len(filings)}")

    for filing in filings:
        print(
            f"\n[{filing['filing_type']}] "
            f"{filing['filing_title']}"
        )
        print(f"URL: {filing['document_url']}")

    save_filings(filings)


if __name__ == "__main__":
    run_discovery()
