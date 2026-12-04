
import logging

from pymongo.errors import PyMongoError

from database.mongodb import connect_to_mongodb


logger = logging.getLogger(__name__)


# ---------------------------------------------------------
# COLLECTION DEFINITIONS
# ---------------------------------------------------------

COLLECTIONS = [
    "companies",
    "filings",
    "financial_data",
    "extracted_evidence",
    "intelligence_reports",
    "processing_logs",
    "research_queries",
]


# ---------------------------------------------------------
# INDEX DEFINITIONS
# ---------------------------------------------------------

def create_database_indexes(db):
    """
    Create the core indexes used by Company Lens.

    Index definitions retain the existing database schema.
    """

    db.companies.create_index(
        [("symbol", 1)],
        unique=True
    )

    db.filings.create_index(
        [
            ("company_symbol", 1),
            ("filing_date", -1)
        ]
    )

    db.extracted_evidence.create_index(
        [
            ("company_symbol", 1),
            ("source_url", 1),
            ("page_number", 1)
        ]
    )

    db.processing_logs.create_index(
        [("run_id", 1)]
    )


# ---------------------------------------------------------
# INITIALIZATION
# ---------------------------------------------------------

def initialize_collections():
    """
    Initialize the core Company Lens collections and indexes.

    Existing documents are not modified or deleted.
    """

    client = None

    try:
        client, db = connect_to_mongodb()

        existing_collections = set(
            db.list_collection_names()
        )

        for collection_name in COLLECTIONS:
            if collection_name not in existing_collections:
                db.create_collection(collection_name)

                logger.info(
                    "Created collection: %s",
                    collection_name
                )

        create_database_indexes(db)

        print("\nCompany Lens database initialization complete.")

        print("\nCore collections:")
        for collection_name in COLLECTIONS:
            print(f"  - {collection_name}")

        print("\nCore database indexes verified.")

        return True

    except PyMongoError:
        logger.exception(
            "MongoDB collection initialization failed."
        )
        raise

    except Exception:
        logger.exception(
            "Unexpected database initialization error."
        )
        raise

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    initialize_collections()
