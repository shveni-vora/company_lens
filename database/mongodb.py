
import os
import logging
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError


# ---------------------------------------------------------
# CONFIGURATION
# ---------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(dotenv_path=ENV_FILE, override=True)

logger = logging.getLogger(__name__)

DEFAULT_DATABASE_NAME = "company_lens"
SERVER_SELECTION_TIMEOUT_MS = 10000


def _get_streamlit_secret(name):
    """Read a Streamlit-hosted secret without requiring Streamlit at import time."""
    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:
        # Local scripts may not have a Streamlit secrets file configured.
        return None


def _get_config_value(name, default=None):
    """Prefer process environment/.env values, then hosted Streamlit secrets."""
    value = os.getenv(name)
    if value is not None and str(value).strip():
        return value
    secret_value = _get_streamlit_secret(name)
    if secret_value is not None and str(secret_value).strip():
        return secret_value
    return default


# ---------------------------------------------------------
# DATABASE CONNECTION
# ---------------------------------------------------------

def connect_to_mongodb():
    """
    Establish and verify a MongoDB connection.

    Returns:
        tuple: (MongoClient, Database)

    Raises:
        ValueError: Missing MongoDB configuration.
        PyMongoError: MongoDB connection or authentication failure.
    """

    mongodb_uri = _get_config_value("MONGODB_URI")
    database_name = _get_config_value(
        "DATABASE_NAME",
        DEFAULT_DATABASE_NAME
    )

    if not mongodb_uri or not mongodb_uri.strip():
        raise ValueError(
            "MONGODB_URI is missing. "
            "Please configure it in the project .env file."
        )

    if not database_name or not database_name.strip():
        raise ValueError(
            "DATABASE_NAME cannot be empty."
        )

    database_name = database_name.strip()

    client = MongoClient(
        mongodb_uri.strip(),
        serverSelectionTimeoutMS=SERVER_SELECTION_TIMEOUT_MS,
        retryWrites=True,
        retryReads=True,
        appname="CompanyLens"
    )

    try:
        # Verify connectivity and authentication.
        client.admin.command("ping")

        db = client[database_name]

        logger.info(
            "MongoDB connection established. Database: %s",
            database_name
        )

        print("MongoDB Atlas connected successfully!")
        print(f"Database: {database_name}")

        return client, db

    except PyMongoError:
        # Never leave a failed client open.
        client.close()

        logger.exception(
            "MongoDB connection verification failed."
        )

        raise


# ---------------------------------------------------------
# CONNECTION TEST
# ---------------------------------------------------------

def test_database_connection():
    """
    Test MongoDB connectivity without exposing credentials.
    """

    client = None

    try:
        client, db = connect_to_mongodb()

        result = db.command("ping")

        if result.get("ok") != 1.0:
            raise RuntimeError(
                "MongoDB ping returned an unexpected response."
            )

        print("PASS: MongoDB connectivity verified.")
        print(f"Connected database: {db.name}")

        return True

    except Exception as error:
        print(
            "FAIL: MongoDB connection test failed: "
            f"{type(error).__name__}: {error}"
        )
        return False

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    test_database_connection()
