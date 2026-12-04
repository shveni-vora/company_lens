
"""
Company Lens - Task-Integrated Document Downloader
Version: 2.2.1

Features:
- Dynamic Indian financial-year detection
- Selective filing downloads
- Parent and per-document Agent Task Ledger tracking
- Shared task-ledger MongoDB connection
- Separate network and metadata-persistence retries
- Existing PDF integrity verification
- SHA-256 integrity hashing
- Unique temporary download files
- Atomic file publishing
- Recovery of files published before MongoDB persistence failed
- Original-download and latest-check audit metadata
- Detailed execution reporting

No external AI API calls are made.
"""

import hashlib
import logging
import re
import time

from datetime import date, datetime, timezone
from pathlib import Path
from uuid import uuid4

import requests

from database.mongodb import connect_to_mongodb

from intelligence.agent_task_ledger import (
    create_task,
    start_task,
    complete_task,
    fail_task,
    retry_task,
)


# ============================================================
# CONFIGURATION
# ============================================================

MODULE_VERSION = "2.2.1"

COMPANY_SYMBOL = "RELIANCE"

BASE_DIR = Path(__file__).resolve().parent.parent
DOWNLOAD_DIR = BASE_DIR / "data" / "raw" / COMPANY_SYMBOL

HEADERS = {
    "User-Agent": "Mozilla/5.0 CompanyLens Research Pipeline"
}

MAX_FILE_SIZE = 100 * 1024 * 1024

REQUEST_TIMEOUT = (15, 90)

MAX_DOWNLOAD_RETRIES = 2
RETRY_BACKOFF_SECONDS = 2

MAX_METADATA_PERSISTENCE_ATTEMPTS = 3
METADATA_RETRY_BACKOFF_SECONDS = 2

TASK_TYPE_PIPELINE = "document_download_pipeline"
TASK_TYPE_DOCUMENT = "document_download"

logger = logging.getLogger(__name__)


# ============================================================
# FINANCIAL YEAR DETECTION
# ============================================================

def get_financial_year_context(reference_date=None):
    """Calculate the current Indian financial year and recent completed years."""

    reference_date = reference_date or date.today()

    if reference_date.month >= 4:
        current_start_year = reference_date.year
    else:
        current_start_year = reference_date.year - 1

    current_end_year = current_start_year + 1

    current_fy_start = date(current_start_year, 4, 1)

    current_fy_label = (
        f"FY {current_start_year}-{current_end_year}"
    )

    completed_years = set()

    for offset in range(1, 4):
        fy_start = current_start_year - offset
        fy_end = fy_start + 1

        completed_years.add(
            f"FY {fy_start}-{fy_end}"
        )

    return {
        "current_fy_start": current_fy_start,
        "current_fy_label": current_fy_label,
        "completed_financial_years": completed_years,
        "current_fy_start_year": current_start_year,
        "current_fy_end_year": current_end_year,
    }


FY_CONTEXT = get_financial_year_context()

CURRENT_FY_START = FY_CONTEXT["current_fy_start"]

TARGET_FINANCIAL_YEARS = (
    FY_CONTEXT["completed_financial_years"]
)


def utc_now():
    return datetime.now(timezone.utc)


# ============================================================
# FILING DATE PARSING
# ============================================================

def parse_filing_date(value):
    """Parse supported filing date formats."""

    if isinstance(value, datetime):
        return value.date()

    if isinstance(value, date):
        return value

    if not isinstance(value, str):
        return None

    value = value.strip()

    formats = [
        "%d %b, %Y",
        "%d %b %Y",
        "%Y-%m-%d",
        "%d-%m-%Y",
    ]

    for date_format in formats:
        try:
            return datetime.strptime(
                value,
                date_format
            ).date()
        except ValueError:
            continue

    try:
        return datetime.fromisoformat(
            value.replace("Z", "+00:00")
        ).date()
    except ValueError:
        return None


# ============================================================
# TARGET FILING SELECTION
# ============================================================

def is_target_filing(filing):
    """Select annual reports, current-FY results and presentations."""

    filing_type = filing.get("filing_type")

    if filing_type == "annual_report":
        return (
            filing.get("financial_year")
            in TARGET_FINANCIAL_YEARS
        )

    if filing_type == "quarterly_result":
        quarter_date = parse_filing_date(
            filing.get("quarter_end_date")
        )

        return bool(
            quarter_date
            and quarter_date >= CURRENT_FY_START
        )

    if filing_type == "financial_presentation":
        title = filing.get("filing_title", "")

        start_year = FY_CONTEXT["current_fy_start_year"]
        end_year = FY_CONTEXT["current_fy_end_year"]

        pattern = (
            rf"\b{start_year}\s*[-\u2013\u2014/]\s*"
            rf"(?:{end_year}|{str(end_year)[-2:]})\b"
        )

        return bool(re.search(pattern, title))

    return False


# ============================================================
# FILE NAMING
# ============================================================

def create_filename(filing):
    """Generate a safe filename unique to the document URL."""

    title = filing.get("filing_title", "document")

    safe_title = re.sub(
        r"[^a-zA-Z0-9_-]+",
        "_",
        title
    ).strip("_")[:90]

    url = filing.get("document_url")

    if not isinstance(url, str) or not url.strip():
        raise ValueError(
            "Filing does not contain a valid document URL."
        )

    url_hash = hashlib.sha256(
        url.encode("utf-8")
    ).hexdigest()[:12]

    return (
        f"{COMPANY_SYMBOL}_{safe_title}_{url_hash}.pdf"
    )


# ============================================================
# EXISTING FILE INTEGRITY VERIFICATION
# ============================================================

def verify_existing_pdf(
    file_path,
    expected_sha256=None,
    expected_size=None,
):
    """
    Verify an existing PDF without changing or deleting it.

    Returns file metadata if valid, otherwise None.
    """

    path = Path(file_path)

    try:
        if not path.is_file():
            return None

        file_size = path.stat().st_size

        if file_size <= 0 or file_size > MAX_FILE_SIZE:
            return None

        if (
            expected_size is not None
            and file_size != expected_size
        ):
            return None

        sha256 = hashlib.sha256()

        with path.open("rb") as file:
            signature = file.read(5)

            if not signature.startswith(b"%PDF-"):
                return None

            file.seek(0)

            for chunk in iter(
                lambda: file.read(1024 * 1024),
                b"",
            ):
                sha256.update(chunk)

        file_hash = sha256.hexdigest()

        if (
            expected_sha256
            and file_hash.lower() != expected_sha256.lower()
        ):
            return None

        return {
            "local_path": str(path.resolve()),
            "sha256": file_hash,
            "file_size_bytes": file_size,
        }

    except (OSError, ValueError):
        logger.exception(
            "Existing file verification failed: %s",
            path
        )
        return None


def find_reusable_download(filing):
    """
    Find a valid previously downloaded PDF.

    Checks the recorded local path first, then the deterministic
    destination filename. Invalid files are not deleted.
    """

    recorded_path = filing.get("local_path")

    expected_hash = filing.get("sha256")
    expected_size = filing.get("file_size_bytes")

    if recorded_path:
        verified = verify_existing_pdf(
            recorded_path,
            expected_sha256=expected_hash,
            expected_size=expected_size,
        )

        if verified:
            return verified

    candidate_path = DOWNLOAD_DIR / create_filename(filing)

    if recorded_path:
        try:
            if (
                Path(recorded_path).resolve()
                == candidate_path.resolve()
            ):
                return None
        except OSError:
            pass

    return verify_existing_pdf(candidate_path)


# ============================================================
# PDF DOWNLOAD AND VALIDATION
# ============================================================

def download_pdf(filing):
    """
    Download and validate a PDF.

    The final file is published atomically only after successful
    download, PDF signature validation and SHA-256 calculation.
    """

    DOWNLOAD_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    filename = create_filename(filing)

    final_path = DOWNLOAD_DIR / filename

    temp_path = DOWNLOAD_DIR / (
        filename + "." + uuid4().hex + ".part"
    )

    sha256 = hashlib.sha256()

    total_size = 0
    first_chunk = True

    try:
        with requests.get(
            filing["document_url"],
            headers=HEADERS,
            stream=True,
            timeout=REQUEST_TIMEOUT,
        ) as response:

            response.raise_for_status()

            content_length = response.headers.get(
                "Content-Length"
            )

            if content_length:
                try:
                    declared_size = int(content_length)
                except ValueError as error:
                    raise ValueError(
                        "Invalid Content-Length response header."
                    ) from error

                if declared_size < 0:
                    raise ValueError(
                        "Negative Content-Length response header."
                    )

                if declared_size > MAX_FILE_SIZE:
                    raise ValueError(
                        "PDF exceeds 100 MB limit."
                    )

            with temp_path.open("wb") as output:
                for chunk in response.iter_content(
                    chunk_size=64 * 1024
                ):
                    if not chunk:
                        continue

                    if first_chunk:
                        if not chunk.startswith(b"%PDF-"):
                            raise ValueError(
                                "Downloaded content is not a valid PDF."
                            )

                        first_chunk = False

                    total_size += len(chunk)

                    if total_size > MAX_FILE_SIZE:
                        raise ValueError(
                            "PDF exceeded 100 MB during download."
                        )

                    sha256.update(chunk)
                    output.write(chunk)

        if first_chunk or total_size == 0:
            raise ValueError(
                "Downloaded file is empty."
            )

        file_hash = sha256.hexdigest()

        # Publish only after complete download and validation.
        temp_path.replace(final_path)

        return {
            "local_path": str(final_path.resolve()),
            "sha256": file_hash,
            "file_size_bytes": total_size,
        }

    except Exception:
        try:
            if temp_path.exists():
                temp_path.unlink()
        except OSError:
            logger.exception(
                "Could not remove temporary download file: %s",
                temp_path
            )

        raise


# ============================================================
# RETRY CLASSIFICATION
# ============================================================

def is_retryable_error(error):
    """Identify transient HTTP and network errors."""

    if isinstance(error, requests.exceptions.SSLError):
        return False

    if isinstance(error, requests.HTTPError):
        response = getattr(error, "response", None)

        if response is None:
            return False

        status_code = response.status_code

        return (
            status_code in (408, 425, 429)
            or 500 <= status_code <= 599
        )

    return isinstance(
        error,
        (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError,
            requests.exceptions.ChunkedEncodingError,
        ),
    )


# ============================================================
# AUDIT METADATA
# ============================================================

def update_latest_check_audit(
    db,
    filing,
    task_id,
    pipeline_run_id,
    outcome,
):
    """Record the latest check without overwriting original download metadata."""

    now = utc_now()

    result = db.filings.update_one(
        {
            "_id": filing["_id"],
            "company_symbol": COMPANY_SYMBOL,
        },
        {
            "$set": {
                "last_download_check_at": now,
                "last_download_check_status": outcome,
                "last_download_task_id": task_id,
                "last_pipeline_run_id": pipeline_run_id,
                "last_download_module_version": MODULE_VERSION,
            }
        }
    )

    if result.matched_count != 1:
        raise RuntimeError(
            "Could not link the latest download check "
            "to its original filing record."
        )


def update_successful_download(
    db,
    filing,
    result,
    task_id,
    pipeline_run_id,
):
    """Persist successful download metadata."""

    now = utc_now()

    update_fields = {
        **result,
        "document_status": "downloaded",
        "downloaded_at": now,
        "download_error": None,
        "download_task_id": task_id,
        "pipeline_run_id": pipeline_run_id,
        "download_module_version": MODULE_VERSION,
        "last_download_check_at": now,
        "last_download_check_status": "downloaded",
        "last_download_task_id": task_id,
        "last_pipeline_run_id": pipeline_run_id,
        "last_download_module_version": MODULE_VERSION,
    }

    update_result = db.filings.update_one(
        {
            "_id": filing["_id"],
            "company_symbol": COMPANY_SYMBOL,
        },
        {
            "$set": update_fields
        }
    )

    if update_result.matched_count != 1:
        raise RuntimeError(
            "Downloaded file could not be linked "
            "to its original filing record."
        )


def update_final_download_failure(
    db,
    filing,
    task_id,
    pipeline_run_id,
    error_message,
):
    """Record final download failure while preserving previous successful-download identifiers."""

    now = utc_now()

    update_fields = {
        "document_status": "download_failed",
        "download_error": error_message,
        "download_failed_at": now,
        "last_download_check_at": now,
        "last_download_check_status": "failed",
        "last_download_task_id": task_id,
        "last_pipeline_run_id": pipeline_run_id,
        "last_download_module_version": MODULE_VERSION,
    }

    result = db.filings.update_one(
        {
            "_id": filing["_id"],
            "company_symbol": COMPANY_SYMBOL,
        },
        {
            "$set": update_fields
        }
    )

    if result.matched_count != 1:
        raise RuntimeError(
            "Could not record final download failure "
            "against its filing record."
        )


# ============================================================
# TASK LEDGER INTEGRATION
# ============================================================

def create_pipeline_task(pipeline_run_id):
    task_id = create_task(
        task_type=TASK_TYPE_PIPELINE,
        description=(
            "Download selected company filings with "
            "task-level monitoring and automatic retries."
        ),
        company_symbol=COMPANY_SYMBOL,
        source_module="pipeline.document_downloader",
        metadata={
            "module_version": MODULE_VERSION,
            "pipeline_run_id": pipeline_run_id,
            "financial_year": FY_CONTEXT["current_fy_label"],
            "max_document_retries": MAX_DOWNLOAD_RETRIES,
        },
        max_retries=0,
    )

    start_task(task_id)

    return task_id


def create_document_task(
    filing,
    pipeline_run_id,
    pipeline_task_id,
):
    document_id = str(filing["_id"])

    task_id = create_task(
        task_type=TASK_TYPE_DOCUMENT,
        description=(
            f"Download filing: "
            f"{filing.get('filing_title', 'Untitled document')}"
        ),
        company_symbol=COMPANY_SYMBOL,
        document_id=document_id,
        document_url=filing.get("document_url"),
        source_module="pipeline.document_downloader",
        metadata={
            "module_version": MODULE_VERSION,
            "pipeline_run_id": pipeline_run_id,
            "pipeline_task_id": pipeline_task_id,
            "filing_type": filing.get("filing_type"),
            "financial_year": filing.get("financial_year"),
            "filing_title": filing.get("filing_title"),
        },
        max_retries=MAX_DOWNLOAD_RETRIES,
    )

    start_task(task_id)

    return task_id


# ============================================================
# TASK COMPLETION / FAILURE HELPERS
# ============================================================

def safely_complete_task(task_id, result_message):
    """Record task completion without undoing a successful operation."""

    try:
        complete_task(
            task_id,
            result_message
        )
        return True

    except Exception:
        logger.exception(
            "Could not complete task %s",
            task_id
        )
        return False


def safely_fail_task(task_id, error_message):
    """Attempt to record task failure without hiding the original error."""

    try:
        fail_task(
            task_id,
            error_message
        )
        return True

    except Exception:
        logger.exception(
            "Could not mark task %s as failed",
            task_id
        )
        return False


# ============================================================
# METADATA PERSISTENCE
# ============================================================

def persist_download_metadata(
    db,
    filing,
    download_result,
    task_id,
    pipeline_run_id,
):
    """
    Retry MongoDB metadata persistence without repeating the
    network download.

    The published PDF is retained if persistence fails.
    """

    for attempt in range(
        1,
        MAX_METADATA_PERSISTENCE_ATTEMPTS + 1,
    ):
        try:
            update_successful_download(
                db=db,
                filing=filing,
                result=download_result,
                task_id=task_id,
                pipeline_run_id=pipeline_run_id,
            )

            return True

        except Exception:
            logger.exception(
                "Metadata persistence failed "
                "(attempt %s/%s) for filing %s",
                attempt,
                MAX_METADATA_PERSISTENCE_ATTEMPTS,
                filing.get("_id"),
            )

            if attempt >= MAX_METADATA_PERSISTENCE_ATTEMPTS:
                return False

            delay = (
                METADATA_RETRY_BACKOFF_SECONDS
                * attempt
            )

            time.sleep(delay)

    return False


# ============================================================
# INDIVIDUAL DOCUMENT PROCESSING
# ============================================================

def process_document(
    filing,
    db,
    pipeline_run_id,
    pipeline_task_id,
):
    """Process one filing with independent download and persistence handling."""

    task_id = create_document_task(
        filing,
        pipeline_run_id,
        pipeline_task_id,
    )

    filing_title = filing.get(
        "filing_title",
        "Untitled document",
    )

    # --------------------------------------------------------
    # REUSE A VERIFIED EXISTING FILE
    # --------------------------------------------------------

    existing_result = find_reusable_download(filing)

    if existing_result:
        recorded_path = filing.get("local_path")

        was_already_registered = False

        if (
            filing.get("document_status") == "downloaded"
            and recorded_path
        ):
            try:
                was_already_registered = (
                    Path(recorded_path).resolve()
                    == Path(existing_result["local_path"]).resolve()
                )
            except OSError:
                was_already_registered = False

        if was_already_registered:
            try:
                update_latest_check_audit(
                    db=db,
                    filing=filing,
                    task_id=task_id,
                    pipeline_run_id=pipeline_run_id,
                    outcome="skipped_existing_file",
                )

            except Exception as error:
                safely_fail_task(
                    task_id,
                    f"Existing-file audit persistence failed: {error}",
                )

                logger.exception(
                    "Existing-file audit update failed for %s",
                    filing_title
                )

                return "failed"

            safely_complete_task(
                task_id,
                (
                    "Download skipped. Existing PDF passed "
                    "file-size, PDF-signature and SHA-256 checks."
                )
            )

            print(
                f"SKIPPED: {filing_title} "
                "(existing PDF integrity verified)"
            )

            return "skipped"

        # Valid file exists but MongoDB metadata is missing
        # or does not point to this verified file.

        print(
            f"RECOVERING: {filing_title} "
            "(valid local PDF already exists)"
        )

        if not persist_download_metadata(
            db=db,
            filing=filing,
            download_result=existing_result,
            task_id=task_id,
            pipeline_run_id=pipeline_run_id,
        ):
            safely_fail_task(
                task_id,
                (
                    "A valid local PDF exists, but MongoDB "
                    "metadata persistence failed. The PDF "
                    "was retained for recovery on the next run."
                )
            )

            return "failed"

        safely_complete_task(
            task_id,
            (
                "Existing PDF verified and filing metadata "
                "successfully recovered without downloading again."
            )
        )

        print(
            f"RECOVERED: {filing_title}"
        )

        return "skipped"

    # --------------------------------------------------------
    # NETWORK DOWNLOAD AND RETRY
    # --------------------------------------------------------

    download_result = None

    while True:
        try:
            print(
                f"\nDownloading: {filing_title}"
            )

            download_result = download_pdf(filing)

            # Network operation succeeded. Exit the retry loop.
            break

        except Exception as error:
            error_message = (
                f"{type(error).__name__}: {error}"
            )

            print(
                f"DOWNLOAD ATTEMPT FAILED: {error_message}"
            )

            try:
                failed_task = fail_task(
                    task_id,
                    error_message
                )

            except Exception:
                logger.exception(
                    "Could not record download attempt failure."
                )
                raise

            retry_count = failed_task["retry_count"]
            retry_limit = failed_task["max_retries"]

            if (
                is_retryable_error(error)
                and retry_count < retry_limit
            ):
                delay = (
                    RETRY_BACKOFF_SECONDS
                    * (2 ** retry_count)
                )

                print(
                    f"Retry scheduled: "
                    f"{retry_count}/{retry_limit}"
                )

                print(
                    f"Waiting {delay} seconds..."
                )

                retry_task(task_id)

                time.sleep(delay)

                start_task(task_id)

                continue

            # No more network retries.
            try:
                update_final_download_failure(
                    db=db,
                    filing=filing,
                    task_id=task_id,
                    pipeline_run_id=pipeline_run_id,
                    error_message=error_message,
                )

            except Exception:
                logger.exception(
                    "Could not persist final download failure "
                    "for filing %s",
                    filing.get("_id"),
                )

            print(
                f"FINAL DOWNLOAD FAILURE: {error_message}"
            )

            return "failed"

    # --------------------------------------------------------
    # METADATA PERSISTENCE
    # --------------------------------------------------------

    # The PDF has already been safely published.
    # MongoDB errors must not trigger another HTTP download.

    if not persist_download_metadata(
        db=db,
        filing=filing,
        download_result=download_result,
        task_id=task_id,
        pipeline_run_id=pipeline_run_id,
    ):
        persistence_error = (
            "PDF download succeeded and the local file was retained, "
            "but MongoDB metadata persistence failed after "
            f"{MAX_METADATA_PERSISTENCE_ATTEMPTS} attempts. "
            "The next pipeline run can recover the existing file."
        )

        safely_fail_task(
            task_id,
            persistence_error
        )

        print(
            f"METADATA PERSISTENCE FAILURE: {filing_title}"
        )

        return "failed"

    # --------------------------------------------------------
    # TASK COMPLETION
    # --------------------------------------------------------

    safely_complete_task(
        task_id,
        (
            f"Download successful. "
            f"Size: {download_result['file_size_bytes']} bytes. "
            f"SHA-256: {download_result['sha256']}"
        )
    )

    print(
        f"DOWNLOAD SUCCESSFUL: {filing_title}"
    )

    print(
        f"Size: {download_result['file_size_bytes']:,} bytes"
    )

    print(
        f"SHA-256: {download_result['sha256']}"
    )

    return "downloaded"


# ============================================================
# PIPELINE EXECUTION
# ============================================================

def run_download_pipeline():
    """Execute the task-integrated download pipeline."""

    print(
        "\nCOMPANY LENS - DOCUMENT DOWNLOAD PIPELINE"
    )
    print("=" * 60)

    pipeline_run_id = str(uuid4())

    pipeline_task_id = None
    pipeline_task_status = "not_started"

    client = None

    summary = {
        "pipeline_run_id": pipeline_run_id,
        "company_symbol": COMPANY_SYMBOL,
        "target_documents": 0,
        "downloaded": 0,
        "skipped": 0,
        "failed": 0,
    }

    print(f"Module version: {MODULE_VERSION}")
    print(f"Pipeline run ID: {pipeline_run_id}")
    print(f"Company: {COMPANY_SYMBOL}")

    print(
        f"Current financial year: "
        f"{FY_CONTEXT['current_fy_label']}"
    )

    print(
        "Completed financial years:",
        sorted(TARGET_FINANCIAL_YEARS)
    )

    try:
        pipeline_task_id = create_pipeline_task(
            pipeline_run_id
        )

        pipeline_task_status = "running"

        print(
            f"Parent task ID: {pipeline_task_id}"
        )

        client, db = connect_to_mongodb()

        all_filings = list(
            db.filings.find({
                "company_symbol": COMPANY_SYMBOL
            })
        )

        selected_filings = [
            filing
            for filing in all_filings
            if is_target_filing(filing)
        ]

        summary["target_documents"] = len(
            selected_filings
        )

        print(
            f"\nTotal registered filings: "
            f"{len(all_filings)}"
        )

        print(
            f"Target documents selected: "
            f"{len(selected_filings)}"
        )

        for filing in selected_filings:
            try:
                outcome = process_document(
                    filing=filing,
                    db=db,
                    pipeline_run_id=pipeline_run_id,
                    pipeline_task_id=pipeline_task_id,
                )

                summary[outcome] += 1

            except Exception as error:
                summary["failed"] += 1

                logger.exception(
                    "Unexpected document-processing failure: %s",
                    filing.get("_id"),
                )

                print(
                    f"DOCUMENT PROCESSING ERROR: "
                    f"{type(error).__name__}: {error}"
                )

        report = (
            f"Target documents: {summary['target_documents']}; "
            f"Downloaded: {summary['downloaded']}; "
            f"Skipped: {summary['skipped']}; "
            f"Failed: {summary['failed']}; "
            f"Run ID: {pipeline_run_id}"
        )

        if summary["failed"] > 0:
            fail_task(
                pipeline_task_id,
                report
            )

            pipeline_task_status = "failed"

        else:
            complete_task(
                pipeline_task_id,
                report
            )

            pipeline_task_status = "completed"

        print(
            "\n========== DOWNLOAD REPORT =========="
        )

        print(
            f"Target documents: {summary['target_documents']}"
        )

        print(
            f"Downloaded: {summary['downloaded']}"
        )

        print(
            f"Skipped: {summary['skipped']}"
        )

        print(
            f"Failed: {summary['failed']}"
        )

        print(
            f"Pipeline task status: {pipeline_task_status}"
        )

        print(
            f"Parent task ID: {pipeline_task_id}"
        )

        print(
            f"Pipeline run ID: {pipeline_run_id}"
        )

        print(
            "\nDocument download pipeline finished."
        )

        return summary

    except Exception as error:
        error_message = (
            f"{type(error).__name__}: {error}"
        )

        print(
            f"\nPIPELINE EXECUTION ERROR: {error_message}"
        )

        if (
            pipeline_task_status == "running"
            and pipeline_task_id
        ):
            safely_fail_task(
                pipeline_task_id,
                error_message
            )

            pipeline_task_status = "failed"

        raise

    finally:
        if client is not None:
            client.close()


# ============================================================
# ENTRY POINT
# ============================================================

def main():
    try:
        summary = run_download_pipeline()

        if summary["failed"] > 0:
            raise SystemExit(1)

    except SystemExit:
        raise

    except Exception as error:
        print(
            f"\nPIPELINE TERMINATED: {error}"
        )

        raise SystemExit(1)


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    main()

