
import logging
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pandas as pd
import requests
from pymongo import UpdateOne

from database.mongodb import connect_to_mongodb


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent

DATA_DIR = BASE_DIR / "data" / "raw"
CSV_PATH = DATA_DIR / "nifty100_constituents.csv"

REGISTRY_URLS = [
    "https://www.niftyindices.com/IndexConstituent/ind_nifty100list.csv",
    "https://archives.nseindia.com/content/indices/ind_nifty100list.csv",
]

EXPECTED_COLUMNS = [
    "Company Name",
    "Industry",
    "Symbol",
]

EXPECTED_COMPANY_COUNT = 100

logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# FETCH REGISTRY
# ---------------------------------------------------------

def fetch_registry():
    """
    Fetch the latest NIFTY 100 constituent CSV.

    Tries the primary official source followed by the
    official NSE archive.
    """

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 Chrome/120.0 Safari/537.36"
        )
    }

    errors = []

    for url in REGISTRY_URLS:
        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=30,
            )

            response.raise_for_status()

            dataframe = pd.read_csv(
                BytesIO(response.content)
            )

            missing = [
                column
                for column in EXPECTED_COLUMNS
                if column not in dataframe.columns
            ]

            if missing:
                raise ValueError(
                    f"Missing expected CSV columns: {missing}"
                )

            return dataframe, response.content

        except Exception as error:
            errors.append(
                f"{url}: {type(error).__name__}: {error}"
            )

            logger.warning(
                "Registry source failed: %s",
                url,
            )

    raise RuntimeError(
        "Unable to fetch NIFTY 100 registry.\n"
        + "\n".join(errors)
    )


# ---------------------------------------------------------
# VALIDATE REGISTRY
# ---------------------------------------------------------

def validate_registry(dataframe):
    """
    Validate and normalize the fetched company registry.
    """

    dataframe = dataframe[EXPECTED_COLUMNS].copy()

    dataframe = dataframe.dropna(
        subset=["Company Name", "Industry", "Symbol"]
    )

    for column in EXPECTED_COLUMNS:
        dataframe[column] = (
            dataframe[column]
            .astype(str)
            .str.strip()
        )

    dataframe["Symbol"] = (
        dataframe["Symbol"].str.upper()
    )

    dataframe = dataframe[
        (dataframe["Company Name"] != "")
        & (dataframe["Industry"] != "")
        & (dataframe["Symbol"] != "")
    ]

    if dataframe["Symbol"].duplicated().any():
        duplicates = dataframe.loc[
            dataframe["Symbol"].duplicated(),
            "Symbol",
        ].tolist()

        raise ValueError(
            f"Duplicate company symbols detected: {duplicates}"
        )

    if len(dataframe) != EXPECTED_COMPANY_COUNT:
        raise ValueError(
            "Registry validation failed. "
            f"Expected {EXPECTED_COMPANY_COUNT} companies, "
            f"received {len(dataframe)}."
        )

    return dataframe


# ---------------------------------------------------------
# SAVE RAW CSV
# ---------------------------------------------------------

def save_registry_csv(content):
    """
    Save the original downloaded CSV for audit purposes.
    """

    DATA_DIR.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary_path = CSV_PATH.with_suffix(".csv.tmp")

    temporary_path.write_bytes(content)

    temporary_path.replace(CSV_PATH)

    logger.info(
        "Registry CSV saved to %s",
        CSV_PATH,
    )


# ---------------------------------------------------------
# DATABASE SYNCHRONIZATION
# ---------------------------------------------------------

def synchronize_registry(db, dataframe):
    """
    Synchronize current NIFTY 100 constituents.

    Existing company metadata such as CIN, BSE code,
    website and sector is preserved.

    Existing company documents are never deleted.
    """

    now = datetime.now(timezone.utc)

    operations = []

    for _, row in dataframe.iterrows():

        symbol = row["Symbol"]

        company_document = {
            "symbol": symbol,
            "company_name": row["Company Name"],
            "industry": row["Industry"],
            "nifty100_member": True,
            "nifty100_last_verified_at": now,
            "updated_at": now,
        }

        insert_defaults = {
            "sector": "Unknown",
            "cin": None,
            "bse_code": None,
            "website": None,
            "registry_status": "active",
            "created_at": now,
        }

        operations.append(
            UpdateOne(
                {"symbol": symbol},
                {
                    "$set": company_document,
                    "$setOnInsert": insert_defaults,
                },
                upsert=True,
            )
        )

    if not operations:
        raise ValueError(
            "No valid company operations were generated."
        )

    result = db.companies.bulk_write(
        operations,
        ordered=False,
    )

    return {
        "inserted": result.upserted_count,
        "modified": result.modified_count,
        "matched": result.matched_count,
        "total": len(operations),
    }


# ---------------------------------------------------------
# MAIN PIPELINE
# ---------------------------------------------------------

def run_registry_update():
    """
    Execute the complete NIFTY 100 registry update.
    """

    client = None

    try:
        print("Fetching NIFTY 100 registry...")

        dataframe, original_content = fetch_registry()

        print("Validating company records...")

        dataframe = validate_registry(dataframe)

        print(
            f"Validation successful: {len(dataframe)} companies."
        )

        save_registry_csv(original_content)

        print("Connecting to MongoDB...")

        client, db = connect_to_mongodb()

        print("Synchronizing company registry...")

        summary = synchronize_registry(
            db,
            dataframe,
        )

        print("\nREGISTRY UPDATE COMPLETED")
        print("-------------------------")
        print(f"Companies processed: {summary['total']}")
        print(f"New companies inserted: {summary['inserted']}")
        print(f"Existing companies modified: {summary['modified']}")
        print(f"Existing companies matched: {summary['matched']}")
        print(f"CSV saved: {CSV_PATH}")

        return summary

    except Exception:
        logger.exception(
            "NIFTY 100 registry update failed."
        )
        raise

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
    )

    run_registry_update()
