"""
Company Lens — NIFTY 100 multi-company ingestion orchestrator.

Discovers annual reports and relevant financial announcements from NSE,
then reuses the existing task-integrated downloader and page-level PDF
extractor for each registered NIFTY 100 company.

Run:
    python -m pipeline.nifty100_batch_pipeline

Useful options:
    --discovery-only
    --limit 5
    --skip-strategic

NSE website JSON endpoints are public website interfaces, not a versioned
developer API. Access can change; failures are recorded per company and
are not silently treated as zero filings.
"""

import argparse
import logging
import re
import time
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from pymongo import UpdateOne

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_COMPANY_LIMIT, get_project_companies


BASE_DIR = Path(__file__).resolve().parent.parent
NSE_BASE_URL = "https://www.nseindia.com"
NSE_API_URL = f"{NSE_BASE_URL}/api"
ANNUAL_REPORTS_URL = f"{NSE_API_URL}/annual-reports"
ANNOUNCEMENTS_URL = f"{NSE_API_URL}/corporate-announcements"
ANNOUNCEMENTS_PAGE = (
    f"{NSE_BASE_URL}/companies-listing/corporate-filings-announcements"
)

REQUEST_TIMEOUT = (15, 60)
MAX_REQUEST_ATTEMPTS = 3
REQUEST_BACKOFF_SECONDS = 2
REQUEST_PACING_SECONDS = 0.35
MAX_ANNUAL_REPORTS_PER_COMPANY = 4

logger = logging.getLogger(__name__)


def utc_now():
    return datetime.now(timezone.utc)


def current_financial_year_start(reference_date=None):
    reference_date = reference_date or date.today()
    return (
        reference_date.year
        if reference_date.month >= 4
        else reference_date.year - 1
    )


def current_financial_year_label(reference_date=None):
    start_year = current_financial_year_start(reference_date)
    return f"FY {start_year}-{start_year + 1}"


def create_nse_session():
    """
    Create a browser-like session without requesting the NSE homepage.

    The public filing JSON endpoints can respond directly, while the NSE
    homepage may time out or abort TLS connections on some networks. Avoid
    making homepage availability a prerequisite for filing discovery.
    """
    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{NSE_BASE_URL}/",
        "X-Requested-With": "XMLHttpRequest",
    })
    return session


def fetch_nse_json(session, url, params):
    """Fetch JSON with bounded retries; never bypass access controls."""
    last_error = None

    for attempt in range(1, MAX_REQUEST_ATTEMPTS + 1):
        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT,
            )
            response.raise_for_status()

            payload = response.json()
            if not isinstance(payload, (dict, list)):
                raise ValueError("NSE returned an unexpected JSON payload.")

            return payload

        except (
            requests.RequestException,
            ValueError,
            requests.exceptions.JSONDecodeError,
        ) as error:
            last_error = error
            if attempt == MAX_REQUEST_ATTEMPTS:
                break
            time.sleep(REQUEST_BACKOFF_SECONDS * attempt)

    raise RuntimeError(
        f"NSE request failed after {MAX_REQUEST_ATTEMPTS} attempts: "
        f"{type(last_error).__name__}: {last_error}"
    ) from last_error


def payload_rows(payload):
    """Normalize the common NSE response shapes into a list of records."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]

    for key in ("data", "rows", "announcements", "result"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]

    return []


def normalize_document_url(value):
    if not isinstance(value, str) or not value.strip():
        return None

    url = urljoin(NSE_BASE_URL, value.strip())
    parsed = urlparse(url)

    if parsed.scheme not in ("http", "https"):
        return None

    if not parsed.path.lower().endswith(".pdf"):
        return None

    return url


def parse_date_value(value):
    """Parse common NSE date formats without guessing missing dates."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None

    value = value.strip()
    if not value:
        return None

    formats = (
        "%Y-%m-%d",
        "%Y-%m-%d %H:%M:%S",
        "%d-%b-%Y",
        "%d-%b-%Y %H:%M:%S",
        "%d-%B-%Y",
        "%d-%B-%Y %H:%M:%S",
        "%d-%m-%Y",
        "%d-%m-%Y %H:%M:%S",
        "%d/%m/%Y",
        "%d/%m/%Y %H:%M:%S",
        "%d %b %Y",
        "%d %b %Y %H:%M:%S",
        "%d %B %Y",
        "%B %d, %Y",
        "%b %d, %Y",
    )

    for date_format in formats:
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date()
    except ValueError:
        return None


def find_period_end(record, title):
    """Resolve a quarter-end only from explicit period metadata or text."""
    for key in (
        "quarter_end_date",
        "quarterEndDate",
        "period_end_date",
        "periodEndDate",
        "period_ended",
        "periodEnded",
        "to_date",
        "toDate",
    ):
        parsed = parse_date_value(record.get(key))
        if parsed:
            return parsed.isoformat()

    text = str(title or "")
    patterns = (
        r"(?:quarter|period)\s+ended?\s*[:\-]?\s*"
        r"(\d{1,2}[-/ ](?:[A-Za-z]{3,9}|\d{1,2})[-/ ,]+\d{4})",
        r"(?:quarter|period)\s+ended?\s*[:\-]?\s*"
        r"([A-Za-z]{3,9}\s+\d{1,2},?\s+\d{4})",
    )

    for pattern in patterns:
        match = re.search(pattern, text, flags=re.IGNORECASE)
        if match:
            parsed = parse_date_value(match.group(1))
            if parsed:
                return parsed.isoformat()

    return None


def classify_announcement(record):
    subject = str(
        record.get("subject")
        or record.get("category")
        or record.get("desc")
        or record.get("description")
        or ""
    )
    summary = str(
        record.get("summary")
        or record.get("attchmntText")
        or record.get("details")
        or ""
    )
    text = f"{subject} {summary}".lower()

    if any(term in text for term in (
        "investor presentation",
        "analyst presentation",
        "earnings presentation",
        "investor meet presentation",
    )):
        return "financial_presentation", subject or summary

    if any(term in text for term in (
        "financial results",
        "quarterly results",
        "quarterly result",
        "integrated filing - financials",
        "integrated filing financials",
        "unaudited financial",
        "audited financial results",
    )):
        return "quarterly_result", subject or summary

    return None, subject or summary


def annual_report_filings(session, company):
    symbol = company["symbol"]
    payload = fetch_nse_json(
        session,
        ANNUAL_REPORTS_URL,
        {"index": "equities", "symbol": symbol},
    )

    rows = payload_rows(payload)
    current_start = current_financial_year_start()
    earliest_start = current_start - 3
    filings = []

    for row in rows:
        url = normalize_document_url(
            row.get("fileName")
            or row.get("file_name")
            or row.get("attachment")
        )
        if not url:
            continue

        try:
            from_year = int(str(row.get("fromYr", row.get("from_year", ""))).strip())
            to_year = int(str(row.get("toYr", row.get("to_year", ""))).strip())
        except (TypeError, ValueError):
            continue

        if from_year < earliest_start or to_year > current_start + 1:
            continue

        financial_year = f"FY {from_year}-{to_year}"
        title = f"Annual Report {financial_year}"
        parsed_url = urlparse(url)

        filings.append({
            "company_symbol": symbol,
            "company_name": company.get("company_name"),
            "filing_title": title,
            "filing_type": "annual_report",
            "document_url": url,
            "source_page": (
                f"{NSE_BASE_URL}/companies-listing/"
                f"corporate-filings-annual-reports?symbol={symbol}"
            ),
            "source_domain": parsed_url.netloc,
            "financial_year": financial_year,
            "quarter_end_date": None,
            "filing_date": parse_date_value(
                row.get("broadcast_dttm")
                or row.get("broadcastDate")
            ),
            "nse_submission_type": row.get("submission_type"),
            "nse_attachment_size": row.get("attFileSize"),
            "discovery_source": "nse_annual_reports",
            "discovered_at": utc_now(),
            "document_status": "discovered",
            "processing_status": "pending",
        })

    filings.sort(
        key=lambda item: item.get("financial_year") or "",
        reverse=True,
    )
    return filings[:MAX_ANNUAL_REPORTS_PER_COMPANY]


def announcement_filings(session, company):
    symbol = company["symbol"]
    start_year = current_financial_year_start()
    from_date = date(start_year, 4, 1)
    to_date = date.today()

    payload = fetch_nse_json(
        session,
        ANNOUNCEMENTS_URL,
        {
            "index": "equities",
            "symbol": symbol,
            "from_date": from_date.strftime("%d-%m-%Y"),
            "to_date": to_date.strftime("%d-%m-%Y"),
        },
    )

    filings = []
    seen_urls = set()

    for row in payload_rows(payload):
        filing_type, title = classify_announcement(row)
        if not filing_type:
            continue

        url = normalize_document_url(
            row.get("attchmntFile")
            or row.get("attachmentUrl")
            or row.get("fileName")
            or row.get("attachment")
        )
        if not url or url in seen_urls:
            continue

        seen_urls.add(url)
        period_end = find_period_end(row, title)

        filing_date = parse_date_value(
            row.get("an_dt")
            or row.get("broadcast_Date")
            or row.get("broadcast_date")
            or row.get("broadcast_dttm")
        )

        # Presentations are selected by the existing downloader's FY rule.
        # The fiscal-year label is added only when the announcement itself
        # was published during the current Indian financial year.
        stored_title = title or filing_type.replace("_", " ").title()
        if (
            filing_type == "financial_presentation"
            and filing_date
            and filing_date >= from_date
            and current_financial_year_label() not in stored_title
        ):
            stored_title = (
                f"{current_financial_year_label()} | {stored_title}"
            )

        parsed_url = urlparse(url)
        filings.append({
            "company_symbol": symbol,
            "company_name": company.get("company_name"),
            "filing_title": stored_title,
            "filing_type": filing_type,
            "document_url": url,
            "source_page": ANNOUNCEMENTS_PAGE,
            "source_domain": parsed_url.netloc,
            "financial_year": (
                current_financial_year_label()
                if filing_type == "financial_presentation"
                else None
            ),
            "quarter_end_date": period_end,
            "filing_date": filing_date,
            "nse_announcement_id": (
                row.get("seq_id")
                or row.get("id")
                or row.get("symbol")
            ),
            "nse_subject": title,
            "discovery_source": "nse_corporate_announcements",
            "discovered_at": utc_now(),
            "document_status": "discovered",
            "processing_status": "pending",
        })

    return filings


def mongo_compatible_value(value):
    """
    Convert Python date values to BSON-compatible UTC datetimes.

    PyMongo supports datetime.datetime but not datetime.date. Keep existing
    datetimes unchanged and recursively normalize nested values so future
    metadata fields cannot reintroduce this write failure.
    """
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(
            value.year,
            value.month,
            value.day,
            tzinfo=timezone.utc,
        )
    if isinstance(value, dict):
        return {
            key: mongo_compatible_value(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [mongo_compatible_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(mongo_compatible_value(item) for item in value)
    return value


def save_discovered_filings(db, filings):
    """Idempotently upsert discovered filing metadata."""
    if not filings:
        return {"discovered": 0, "inserted": 0, "existing": 0}

    db.filings.create_index("document_url", unique=True)

    operations = []
    for filing in filings:
        url = filing["document_url"]
        fields = mongo_compatible_value({
            key: value
            for key, value in filing.items()
            if key not in ("document_status", "processing_status")
        })
        operations.append(
            UpdateOne(
                {"document_url": url},
                {
                    "$set": fields,
                    "$setOnInsert": {
                        "document_status": "discovered",
                        "processing_status": "pending",
                        "created_at": utc_now(),
                    },
                },
                upsert=True,
            )
        )

    result = db.filings.bulk_write(operations, ordered=False)
    return {
        "discovered": len(filings),
        "inserted": result.upserted_count,
        "existing": len(filings) - result.upserted_count,
    }


def update_company_stage(db, symbol, **fields):
    fields["nifty100_pipeline.last_updated_at"] = utc_now()
    db.companies.update_one(
        {"symbol": symbol},
        {"$set": fields},
    )


def load_nifty100_companies(db):
    """Load only the 57-company final project cohort.

    The remaining registered companies stay in MongoDB but are not processed
    by the final-project batch pipeline.
    """
    return [
        {
            "symbol": company["symbol"],
            "company_name": company.get("company_name"),
            "industry": company.get("industry"),
        }
        for company in get_project_companies(db)
        if isinstance(company.get("symbol"), str)
        and company["symbol"].strip()
    ]

def discover_one_company(session, db, company):
    symbol = company["symbol"].strip().upper()
    errors = []
    filings = []

    update_company_stage(
        db,
        symbol,
        **{
            "nifty100_pipeline.discovery_status": "running",
            "nifty100_pipeline.last_run_at": utc_now(),
        },
    )

    try:
        filings.extend(annual_report_filings(session, company))
    except Exception as error:
        errors.append(f"annual_reports: {type(error).__name__}: {error}")

    time.sleep(REQUEST_PACING_SECONDS)

    try:
        filings.extend(announcement_filings(session, company))
    except Exception as error:
        errors.append(
            f"corporate_announcements: {type(error).__name__}: {error}"
        )

    # De-duplicate across the annual-report and announcement sources.
    unique = {}
    for filing in filings:
        unique[filing["document_url"]] = filing
    filings = list(unique.values())

    save_result = save_discovered_filings(db, filings)

    if filings and not errors:
        status = "completed"
    elif filings:
        status = "partial"
    elif errors:
        status = "failed"
    else:
        status = "no_filings_found"

    update_company_stage(
        db,
        symbol,
        **{
            "nifty100_pipeline.discovery_status": status,
            "nifty100_pipeline.discovered_filing_count": (
                save_result["discovered"]
            ),
            "nifty100_pipeline.discovery_errors": errors,
            "nifty100_pipeline.discovery_completed_at": utc_now(),
        },
    )

    return {
        "company_symbol": symbol,
        **save_result,
        "status": status,
        "errors": errors,
    }


def run_company_download(symbol):
    """Reuse the tested downloader, scoped to one company at a time."""
    from pipeline import document_downloader as downloader

    old_symbol = downloader.COMPANY_SYMBOL
    old_directory = downloader.DOWNLOAD_DIR

    try:
        downloader.COMPANY_SYMBOL = symbol
        downloader.DOWNLOAD_DIR = BASE_DIR / "data" / "raw" / symbol
        return downloader.run_download_pipeline()
    finally:
        downloader.COMPANY_SYMBOL = old_symbol
        downloader.DOWNLOAD_DIR = old_directory


def run_company_extraction(symbol):
    """Reuse the existing page-level extractor, scoped to one company."""
    from pipeline import pdf_extractor as extractor

    old_symbol = extractor.COMPANY_SYMBOL
    old_directory = extractor.PROCESSED_DIR

    try:
        extractor.COMPANY_SYMBOL = symbol
        extractor.PROCESSED_DIR = (
            BASE_DIR / "data" / "processed" / symbol
        )
        extractor.run_extraction_pipeline()
    finally:
        extractor.COMPANY_SYMBOL = old_symbol
        extractor.PROCESSED_DIR = old_directory


def run_company_strategic_analysis(symbol):
    """Run the v1.4 tracker for exactly one cohort company."""
    from intelligence import strategic_change_tracker as tracker

    outcome = tracker.run_strategic_change_tracker(
        company_symbol=symbol,
        persist=True,
    )
    return outcome.get("company_results", [{}])[0].get(
        "status",
        "failed",
    ) if outcome.get("company_results") else (
        "completed"
        if outcome.get("companies_completed", 0) > 0
        else "insufficient_data"
    )


def is_complete_page_archive(page_numbers, expected_page_count):
    """Return True only for a complete, contiguous 1-based page archive."""
    if not isinstance(expected_page_count, int) or expected_page_count <= 0:
        return False
    try:
        actual = sorted(int(number) for number in page_numbers if number is not None)
    except (TypeError, ValueError):
        return False
    return actual == list(range(1, expected_page_count + 1))


def count_company_pipeline_records(db, symbol):
    total = db.filings.count_documents({"company_symbol": symbol})
    downloaded = db.filings.count_documents({
        "company_symbol": symbol,
        "document_status": "downloaded",
        "local_path": {"$type": "string", "$ne": ""},
        "sha256": {"$type": "string", "$ne": ""},
    })

    # Count a document as extracted only when its persisted page archive
    # is complete, contiguous and matches the filing's recorded page count.
    extracted_hashes = set()
    page_cache = {}
    downloaded_filings = list(db.filings.find(
        {
            "company_symbol": symbol,
            "document_status": "downloaded",
        },
        {
            "_id": 0,
            "sha256": 1,
            "page_count": 1,
        },
    ))
    for filing in downloaded_filings:
        document_hash = filing.get("sha256")
        expected_pages = filing.get("page_count")
        if not document_hash or not isinstance(expected_pages, int) or expected_pages <= 0:
            continue
        if document_hash not in page_cache:
            page_cache[document_hash] = db.document_pages.distinct(
                "page_number",
                {
                    "company_symbol": symbol,
                    "document_sha256": document_hash,
                },
            )
        if is_complete_page_archive(page_cache[document_hash], expected_pages):
            extracted_hashes.add(document_hash)
    extracted = len(extracted_hashes)

    failed_downloads = db.filings.count_documents({
        "company_symbol": symbol,
        "document_status": "download_failed",
    })
    failed_extractions = db.filings.count_documents({
        "company_symbol": symbol,
        "extraction_status": "failed",
    })

    annual_hashes = {
        filing.get("sha256")
        for filing in db.filings.find(
            {
                "company_symbol": symbol,
                "filing_type": "annual_report",
                "sha256": {"$type": "string", "$ne": ""},
            },
            {"_id": 0, "sha256": 1},
        )
        if filing.get("sha256")
    }
    annual_reports_extracted = len(annual_hashes.intersection(extracted_hashes))

    return {
        "registered_filings": total,
        "downloaded_filings": downloaded,
        "extracted_filings": extracted,
        "failed_downloads": failed_downloads,
        "failed_extractions": failed_extractions,
        "annual_reports_extracted": annual_reports_extracted,
    }


def classify_company_download_status(summary):
    """Classify the company download stage from verified document outcomes.

    A zero-target run is never reported as completed. A skipped document is
    counted as successful only because the downloader verifies the existing
    PDF signature, file size and SHA-256 before returning that outcome.
    """
    target = int(summary.get("target_documents", 0) or 0)
    downloaded = int(summary.get("downloaded", 0) or 0)
    skipped = int(summary.get("skipped", 0) or 0)
    failed = int(summary.get("failed", 0) or 0)
    successful = downloaded + skipped

    if target <= 0:
        return "no_target_documents"
    if successful == target and failed == 0:
        return "completed"
    if successful > 0:
        return "partial"
    return "failed"


def classify_company_extraction_status(summary):
    """Classify extraction only when every downloaded filing has persisted pages.

    A company with no downloaded PDFs is not complete. Partial page coverage
    remains partial even when the extractor did not raise an exception.
    """
    downloaded = int(summary.get("downloaded_filings", 0) or 0)
    extracted = int(summary.get("extracted_filings", 0) or 0)
    failed = int(summary.get("failed_extractions", 0) or 0)

    if downloaded <= 0:
        return "no_downloaded_documents"
    if extracted == downloaded and failed == 0:
        return "completed"
    if extracted > 0:
        return "partial"
    return "failed"


def run_batch_pipeline(
    limit=None,
    discovery_only=False,
    skip_strategic=False,
):
    client, db = connect_to_mongodb()
    session = None

    try:
        companies = load_nifty100_companies(db)
        if (limit is None or limit >= PROJECT_COMPANY_LIMIT) and len(companies) != PROJECT_COMPANY_LIMIT:
            raise RuntimeError(
                f"Full-cohort ingestion requires exactly {PROJECT_COMPANY_LIMIT} registered "
                f"project companies; found {len(companies)}. Missing registry members must "
                "be resolved before a 57-company run."
            )
        if limit:
            companies = companies[:limit]

        if not companies:
            raise RuntimeError(
                "No registered companies found. Run the NIFTY 100 registry update first."
            )

        print("\n========== COMPANY LENS 57-COMPANY PROJECT PIPELINE ==========")
        print("Project cohort companies selected:", len(companies))
        print("Discovery source: NSE public corporate filings")
        print("Current financial year:", current_financial_year_label())

        session = create_nse_session()
        discovery_results = []

        for index, company in enumerate(companies, start=1):
            symbol = company["symbol"].strip().upper()
            print(f"\n[{index}/{len(companies)}] DISCOVERY — {symbol}")

            try:
                result = discover_one_company(session, db, company)
            except Exception as error:
                logger.exception("Discovery failed for %s", symbol)
                result = {
                    "company_symbol": symbol,
                    "status": "failed",
                    "errors": [f"{type(error).__name__}: {error}"],
                    "discovered": 0,
                    "inserted": 0,
                    "existing": 0,
                }
                update_company_stage(
                    db,
                    symbol,
                    **{
                        "nifty100_pipeline.discovery_status": "failed",
                        "nifty100_pipeline.discovery_errors": result["errors"],
                    },
                )

            discovery_results.append(result)
            print(
                "Status:", result["status"],
                "| discovered:", result.get("discovered", 0),
                "| new:", result.get("inserted", 0),
            )

        if discovery_only:
            return {
                "companies": len(companies),
                "discovery": discovery_results,
                "mode": "discovery_only",
            }

        download_results = []
        extraction_results = []
        strategic_results = []

        for index, company in enumerate(companies, start=1):
            symbol = company["symbol"].strip().upper()
            print(f"\n[{index}/{len(companies)}] DOWNLOAD — {symbol}")

            update_company_stage(
                db,
                symbol,
                **{"nifty100_pipeline.download_status": "running"},
            )

            try:
                download_summary = run_company_download(symbol)
                download_status = classify_company_download_status(
                    download_summary
                )
                download_results.append({
                    "company_symbol": symbol,
                    "status": download_status,
                    **download_summary,
                })
            except Exception as error:
                logger.exception("Download pipeline failed for %s", symbol)
                download_status = "failed"
                download_results.append({
                    "company_symbol": symbol,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                })

            update_company_stage(
                db,
                symbol,
                **{
                    "nifty100_pipeline.download_status": download_status,
                    "nifty100_pipeline.download_completed_at": utc_now(),
                },
            )

            print(f"\n[{index}/{len(companies)}] PDF EXTRACTION — {symbol}")
            update_company_stage(
                db,
                symbol,
                **{"nifty100_pipeline.extraction_status": "running"},
            )

            try:
                run_company_extraction(symbol)
                counts = count_company_pipeline_records(db, symbol)
                extraction_status = classify_company_extraction_status(
                    counts
                )
                extraction_results.append({
                    "company_symbol": symbol,
                    "status": extraction_status,
                    **counts,
                })
            except Exception as error:
                logger.exception("PDF extraction failed for %s", symbol)
                counts = count_company_pipeline_records(db, symbol)
                extraction_status = "failed"
                extraction_results.append({
                    "company_symbol": symbol,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                    **counts,
                })

            update_company_stage(
                db,
                symbol,
                **{
                    "nifty100_pipeline.extraction_status": extraction_status,
                    "nifty100_pipeline.extraction_completed_at": utc_now(),
                    "nifty100_pipeline.extraction_counts": counts,
                },
            )

            if not skip_strategic:
                print(f"\n[{index}/{len(companies)}] STRATEGIC ANALYSIS — {symbol}")
                if counts["annual_reports_extracted"] < 2:
                    strategic_status = "insufficient_annual_reports"
                else:
                    try:
                        strategic_status = run_company_strategic_analysis(symbol)
                    except Exception as error:
                        logger.exception(
                            "Strategic analysis failed for %s",
                            symbol,
                        )
                        strategic_status = "failed"
                        strategic_results.append({
                            "company_symbol": symbol,
                            "status": strategic_status,
                            "error": f"{type(error).__name__}: {error}",
                        })

                if strategic_status != "failed":
                    strategic_results.append({
                        "company_symbol": symbol,
                        "status": strategic_status,
                    })

                update_company_stage(
                    db,
                    symbol,
                    **{
                        "nifty100_pipeline.strategic_status": strategic_status,
                        "nifty100_pipeline.strategic_completed_at": utc_now(),
                    },
                )

        # A full 57-company run also refreshes the financial candidates,
        # validation, performance and anomaly layers before rebuilding the
        # portfolio scorecard, radar and evidence graph. Partial --limit runs
        # keep their existing portfolio-only refresh behaviour.
        intelligence_summary = None
        if len(companies) == PROJECT_COMPANY_LIMIT:
            from pipeline.run_project_intelligence import run_project_intelligence

            print("\n========== FINANCIAL INTELLIGENCE REFRESH ==========")
            intelligence_summary = run_project_intelligence(
                write=True,
                include_strategic=False,
            )
        else:
            from intelligence.company_intelligence_scorecard import (
                generate_company_intelligence_scorecard,
            )
            from intelligence.cross_company_opportunity_radar import (
                generate_cross_company_radar,
            )
            from intelligence.evidence_graph import generate_evidence_graph

            print("\n========== PORTFOLIO INTELLIGENCE REFRESH ==========")
            generate_company_intelligence_scorecard()
            generate_cross_company_radar()
            generate_evidence_graph()

        return {
            "companies": len(companies),
            "discovery": discovery_results,
            "downloads": download_results,
            "extractions": extraction_results,
            "strategic": strategic_results,
            "intelligence": intelligence_summary,
            "mode": "full_pipeline",
        }

    finally:
        if session is not None:
            session.close()
        client.close()


def main():
    parser = argparse.ArgumentParser(
        description="Discover, download and extract NIFTY 100 company filings."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N registered companies.",
    )
    parser.add_argument(
        "--discovery-only",
        action="store_true",
        help="Discover and register filings without downloading PDFs.",
    )
    parser.add_argument(
        "--skip-strategic",
        action="store_true",
        help="Skip the strategic change tracker stage.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer.")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    summary = run_batch_pipeline(
        limit=args.limit,
        discovery_only=args.discovery_only,
        skip_strategic=args.skip_strategic,
    )

    print("\n========== NIFTY 100 PIPELINE SUMMARY ==========")
    print("Companies processed:", summary["companies"])
    print("Mode:", summary["mode"])
    print("Discovery statuses:")
    for item in summary["discovery"]:
        print(
            f"  {item['company_symbol']}: "
            f"{item['status']} ({item.get('discovered', 0)} filings)"
        )

    if summary["mode"] == "full_pipeline":
        print("\nDownload statuses:")
        for item in summary["downloads"]:
            print(
                f"  {item['company_symbol']}: {item['status']}"
            )

        print("\nExtraction statuses:")
        for item in summary["extractions"]:
            print(
                f"  {item['company_symbol']}: {item['status']} "
                f"({item.get('extracted_filings', 0)} documents)"
            )

        if summary.get("strategic"):
            print("\nStrategic statuses:")
            for item in summary["strategic"]:
                print(
                    f"  {item['company_symbol']}: {item['status']}"
                )


if __name__ == "__main__":
    main()
    total = db.filings.count_documents({"company_symbol": symbol})
    downloaded = db.filings.count_documents({
        "company_symbol": symbol,
        "document_status": "downloaded",
        "local_path": {"$type": "string", "$ne": ""},
        "sha256": {"$type": "string", "$ne": ""},
    })

    # Count a document as extracted only when its persisted page archive
    # is complete, contiguous and matches the filing's recorded page count.
    extracted_hashes = set()
    page_cache = {}
    downloaded_filings = list(db.filings.find(
        {
            "company_symbol": symbol,
            "document_status": "downloaded",
        },
        {
            "_id": 0,
            "sha256": 1,
            "page_count": 1,
        },
    ))
    for filing in downloaded_filings:
        document_hash = filing.get("sha256")
        expected_pages = filing.get("page_count")
        if not document_hash or not isinstance(expected_pages, int) or expected_pages <= 0:
            continue
        if document_hash not in page_cache:
            page_cache[document_hash] = db.document_pages.distinct(
                "page_number",
                {
                    "company_symbol": symbol,
                    "document_sha256": document_hash,
                },
            )
        if is_complete_page_archive(page_cache[document_hash], expected_pages):
            extracted_hashes.add(document_hash)
    extracted = len(extracted_hashes)

    failed_downloads = db.filings.count_documents({
        "company_symbol": symbol,
        "document_status": "download_failed",
    })
    failed_extractions = db.filings.count_documents({
        "company_symbol": symbol,
        "extraction_status": "failed",
    })

    annual_hashes = {
        filing.get("sha256")
        for filing in db.filings.find(
            {
                "company_symbol": symbol,
                "filing_type": "annual_report",
                "sha256": {"$type": "string", "$ne": ""},
            },
            {"_id": 0, "sha256": 1},
        )
        if filing.get("sha256")
    }
    annual_reports_extracted = len(annual_hashes.intersection(extracted_hashes))

    return {
        "registered_filings": total,
        "downloaded_filings": downloaded,
        "extracted_filings": extracted,
        "failed_downloads": failed_downloads,
        "failed_extractions": failed_extractions,
        "annual_reports_extracted": annual_reports_extracted,
    }


def classify_company_download_status(summary):
    """Classify the company download stage from verified document outcomes.

    A zero-target run is never reported as completed. A skipped document is
    counted as successful only because the downloader verifies the existing
    PDF signature, file size and SHA-256 before returning that outcome.
    """
    target = int(summary.get("target_documents", 0) or 0)
    downloaded = int(summary.get("downloaded", 0) or 0)
    skipped = int(summary.get("skipped", 0) or 0)
    failed = int(summary.get("failed", 0) or 0)
    successful = downloaded + skipped

    if target <= 0:
        return "no_target_documents"
    if successful == target and failed == 0:
        return "completed"
    if successful > 0:
        return "partial"
    return "failed"


def classify_company_extraction_status(summary):
    """Classify extraction only when every downloaded filing has persisted pages.

    A company with no downloaded PDFs is not complete. Partial page coverage
    remains partial even when the extractor did not raise an exception.
    """
    downloaded = int(summary.get("downloaded_filings", 0) or 0)
    extracted = int(summary.get("extracted_filings", 0) or 0)
    failed = int(summary.get("failed_extractions", 0) or 0)

    if downloaded <= 0:
        return "no_downloaded_documents"
    if extracted == downloaded and failed == 0:
        return "completed"
    if extracted > 0:
        return "partial"
    return "failed"


def run_batch_pipeline(
    limit=None,
    discovery_only=False,
    skip_strategic=False,
):
    client, db = connect_to_mongodb()
    session = None

    try:
        companies = load_nifty100_companies(db)
        if (limit is None or limit >= PROJECT_COMPANY_LIMIT) and len(companies) != PROJECT_COMPANY_LIMIT:
            raise RuntimeError(
                f"Full-cohort ingestion requires exactly {PROJECT_COMPANY_LIMIT} registered "
                f"project companies; found {len(companies)}. Missing registry members must "
                "be resolved before a 57-company run."
            )
        if limit:
            companies = companies[:limit]

        if not companies:
            raise RuntimeError(
                "No registered companies found. Run the NIFTY 100 registry update first."
            )

        print("\n========== COMPANY LENS 57-COMPANY PROJECT PIPELINE ==========")
        print("Project cohort companies selected:", len(companies))
        print("Discovery source: NSE public corporate filings")
        print("Current financial year:", current_financial_year_label())

        session = create_nse_session()
        discovery_results = []

        for index, company in enumerate(companies, start=1):
            symbol = company["symbol"].strip().upper()
            print(f"\n[{index}/{len(companies)}] DISCOVERY — {symbol}")

            try:
                result = discover_one_company(session, db, company)
            except Exception as error:
                logger.exception("Discovery failed for %s", symbol)
                result = {
                    "company_symbol": symbol,
                    "status": "failed",
                    "errors": [f"{type(error).__name__}: {error}"],
                    "discovered": 0,
                    "inserted": 0,
                    "existing": 0,
                }
                update_company_stage(
                    db,
                    symbol,
                    **{
                        "nifty100_pipeline.discovery_status": "failed",
                        "nifty100_pipeline.discovery_errors": result["errors"],
                    },
                )

            discovery_results.append(result)
            print(
                "Status:", result["status"],
                "| discovered:", result.get("discovered", 0),
                "| new:", result.get("inserted", 0),
            )

        if discovery_only:
            return {
                "companies": len(companies),
                "discovery": discovery_results,
                "mode": "discovery_only",
            }

        download_results = []
        extraction_results = []
        strategic_results = []

        for index, company in enumerate(companies, start=1):
            symbol = company["symbol"].strip().upper()
            print(f"\n[{index}/{len(companies)}] DOWNLOAD — {symbol}")

            update_company_stage(
                db,
                symbol,
                **{"nifty100_pipeline.download_status": "running"},
            )

            try:
                download_summary = run_company_download(symbol)
                download_status = classify_company_download_status(
                    download_summary
                )
                download_results.append({
                    "company_symbol": symbol,
                    "status": download_status,
                    **download_summary,
                })
            except Exception as error:
                logger.exception("Download pipeline failed for %s", symbol)
                download_status = "failed"
                download_results.append({
                    "company_symbol": symbol,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                })

            update_company_stage(
                db,
                symbol,
                **{
                    "nifty100_pipeline.download_status": download_status,
                    "nifty100_pipeline.download_completed_at": utc_now(),
                },
            )

            print(f"\n[{index}/{len(companies)}] PDF EXTRACTION — {symbol}")
            update_company_stage(
                db,
                symbol,
                **{"nifty100_pipeline.extraction_status": "running"},
            )

            try:
                run_company_extraction(symbol)
                counts = count_company_pipeline_records(db, symbol)
                extraction_status = classify_company_extraction_status(
                    counts
                )
                extraction_results.append({
                    "company_symbol": symbol,
                    "status": extraction_status,
                    **counts,
                })
            except Exception as error:
                logger.exception("PDF extraction failed for %s", symbol)
                counts = count_company_pipeline_records(db, symbol)
                extraction_status = "failed"
                extraction_results.append({
                    "company_symbol": symbol,
                    "status": "failed",
                    "error": f"{type(error).__name__}: {error}",
                    **counts,
                })

            update_company_stage(
                db,
                symbol,
                **{
                    "nifty100_pipeline.extraction_status": extraction_status,
                    "nifty100_pipeline.extraction_completed_at": utc_now(),
                    "nifty100_pipeline.extraction_counts": counts,
                },
            )

            if not skip_strategic:
                print(f"\n[{index}/{len(companies)}] STRATEGIC ANALYSIS — {symbol}")
                if counts["annual_reports_extracted"] < 2:
                    strategic_status = "insufficient_annual_reports"
                else:
                    try:
                        strategic_status = run_company_strategic_analysis(symbol)
                    except Exception as error:
                        logger.exception(
                            "Strategic analysis failed for %s",
                            symbol,
                        )
                        strategic_status = "failed"
                        strategic_results.append({
                            "company_symbol": symbol,
                            "status": strategic_status,
                            "error": f"{type(error).__name__}: {error}",
                        })

                if strategic_status != "failed":
                    strategic_results.append({
                        "company_symbol": symbol,
                        "status": strategic_status,
                    })

                update_company_stage(
                    db,
                    symbol,
                    **{
                        "nifty100_pipeline.strategic_status": strategic_status,
                        "nifty100_pipeline.strategic_completed_at": utc_now(),
                    },
                )

        # A full 57-company run also refreshes the financial candidates,
        # validation, performance and anomaly layers before rebuilding the
        # portfolio scorecard, radar and evidence graph. Partial --limit runs
        # keep their existing portfolio-only refresh behaviour.
        intelligence_summary = None
        if len(companies) == PROJECT_COMPANY_LIMIT:
            from pipeline.run_project_intelligence import run_project_intelligence

            print("\n========== FINANCIAL INTELLIGENCE REFRESH ==========")
            intelligence_summary = run_project_intelligence(
                write=True,
                include_strategic=False,
            )
        else:
            from intelligence.company_intelligence_scorecard import (
                generate_company_intelligence_scorecard,
            )
            from intelligence.cross_company_opportunity_radar import (
                generate_cross_company_radar,
            )
            from intelligence.evidence_graph import generate_evidence_graph

            print("\n========== PORTFOLIO INTELLIGENCE REFRESH ==========")
            generate_company_intelligence_scorecard()
            generate_cross_company_radar()
            generate_evidence_graph()

        return {
            "companies": len(companies),
            "discovery": discovery_results,
            "downloads": download_results,
            "extractions": extraction_results,
            "strategic": strategic_results,
            "intelligence": intelligence_summary,
            "mode": "full_pipeline",
        }

    finally:
        if session is not None:
            session.close()
        client.close()


def main():
    parser = argparse.ArgumentParser(
        description="Discover, download and extract NIFTY 100 company filings."
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Process only the first N registered companies.",
    )
    parser.add_argument(
        "--discovery-only",
        action="store_true",
        help="Discover and register filings without downloading PDFs.",
    )
    parser.add_argument(
        "--skip-strategic",
        action="store_true",
        help="Skip the strategic change tracker stage.",
    )
    args = parser.parse_args()

    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer.")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    summary = run_batch_pipeline(
        limit=args.limit,
        discovery_only=args.discovery_only,
        skip_strategic=args.skip_strategic,
    )

    print("\n========== NIFTY 100 PIPELINE SUMMARY ==========")
    print("Companies processed:", summary["companies"])
    print("Mode:", summary["mode"])
    print("Discovery statuses:")
    for item in summary["discovery"]:
        print(
            f"  {item['company_symbol']}: "
            f"{item['status']} ({item.get('discovered', 0)} filings)"
        )

    if summary["mode"] == "full_pipeline":
        print("\nDownload statuses:")
        for item in summary["downloads"]:
            print(
                f"  {item['company_symbol']}: {item['status']}"
            )

        print("\nExtraction statuses:")
        for item in summary["extractions"]:
            print(
                f"  {item['company_symbol']}: {item['status']} "
                f"({item.get('extracted_filings', 0)} documents)"
            )

        if summary.get("strategic"):
            print("\nStrategic statuses:")
            for item in summary["strategic"]:
                print(
                    f"  {item['company_symbol']}: {item['status']}"
                )


if __name__ == "__main__":
    main()
