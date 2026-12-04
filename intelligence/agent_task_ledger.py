
"""
Company Lens — Agent Task Ledger
Version: 1.1.0

Persistent task tracking for Company Lens agents.

Supported lifecycle:
PENDING -> RUNNING -> COMPLETED
PENDING -> RUNNING -> FAILED -> PENDING (retry)

Improvements:
- Reuses one MongoDB client per Python process.
- Initializes indexes once per process.
- Avoids repeated connection handshakes for every task operation.
- Preserves task history and existing task records.
- Retains the existing public function signatures.
- Preserves UTC-safe duration calculations.

No external AI API calls are made by this module.
"""

from datetime import datetime, timezone
from uuid import uuid4
from typing import Optional
from threading import Lock

from database.mongodb import connect_to_mongodb


MODULE_VERSION = "1.1.0"
COLLECTION_NAME = "agent_tasks"

VALID_STATUSES = {
    "pending",
    "running",
    "completed",
    "failed",
}

# Shared MongoDB connection for this Python process.
_MONGO_CLIENT = None
_TASK_COLLECTION = None
_INDEXES_INITIALIZED = False

_CONNECTION_LOCK = Lock()


# ============================================================
# DATE AND TIME UTILITIES
# ============================================================

def utc_now():
    """Return a timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def normalize_utc_datetime(value):
    """
    Normalize a datetime to timezone-aware UTC.

    MongoDB may return timezone-naive UTC datetimes depending
    on the client's timezone decoding configuration.
    """

    if value is None:
        return None

    if not isinstance(value, datetime):
        raise TypeError("Expected a datetime value.")

    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)

    return value.astimezone(timezone.utc)


def calculate_duration(start_time, end_time=None):
    """Calculate elapsed seconds safely."""

    start = normalize_utc_datetime(start_time)

    end = normalize_utc_datetime(
        end_time or utc_now()
    )

    if start is None:
        return None

    return round(
        max(0.0, (end - start).total_seconds()),
        3
    )


# ============================================================
# SHARED MONGODB CONNECTION
# ============================================================

def get_task_collection():
    """
    Return the shared MongoDB client and task collection.

    The connection and indexes are initialized once per process.
    Subsequent task operations reuse the same MongoClient.

    PyMongo MongoClient is designed to be thread-safe.
    """

    global _MONGO_CLIENT
    global _TASK_COLLECTION
    global _INDEXES_INITIALIZED

    if (
        _MONGO_CLIENT is not None
        and _TASK_COLLECTION is not None
        and _INDEXES_INITIALIZED
    ):
        return _MONGO_CLIENT, _TASK_COLLECTION

    with _CONNECTION_LOCK:

        # Another thread may have initialized the connection
        # while this thread was waiting for the lock.
        if (
            _MONGO_CLIENT is not None
            and _TASK_COLLECTION is not None
            and _INDEXES_INITIALIZED
        ):
            return _MONGO_CLIENT, _TASK_COLLECTION

        new_client = None

        try:

            new_client, db = connect_to_mongodb()

            collection = db[COLLECTION_NAME]

            # Initialize indexes once.
            collection.create_index(
                "task_id",
                unique=True,
                name="unique_task_id"
            )

            collection.create_index(
                [
                    ("company_symbol", 1),
                    ("status", 1)
                ],
                name="company_status"
            )

            collection.create_index(
                [
                    ("task_type", 1),
                    ("created_at", -1)
                ],
                name="task_type_created_at"
            )

            collection.create_index(
                [
                    ("status", 1),
                    ("created_at", -1)
                ],
                name="status_created_at"
            )

            _MONGO_CLIENT = new_client
            _TASK_COLLECTION = collection
            _INDEXES_INITIALIZED = True

            print(
                "Agent Task Ledger: shared MongoDB connection initialized."
            )

            return _MONGO_CLIENT, _TASK_COLLECTION

        except Exception:

            if new_client is not None:
                new_client.close()

            _MONGO_CLIENT = None
            _TASK_COLLECTION = None
            _INDEXES_INITIALIZED = False

            raise


def close_task_ledger_connection():
    """
    Explicitly close the shared connection.

    Use at the end of standalone scripts or controlled shutdown.
    Do not call between individual task operations.
    """

    global _MONGO_CLIENT
    global _TASK_COLLECTION
    global _INDEXES_INITIALIZED

    with _CONNECTION_LOCK:

        if _MONGO_CLIENT is not None:
            _MONGO_CLIENT.close()

        _MONGO_CLIENT = None
        _TASK_COLLECTION = None
        _INDEXES_INITIALIZED = False


# ============================================================
# SERIALIZATION AND RETRIEVAL
# ============================================================

def serialize_task(task):
    """Convert a MongoDB task document into a display-friendly dictionary."""

    if task is None:
        return None

    task["_id"] = str(task["_id"])

    return task


def get_task_after_update(collection, task_id):
    """Read the latest task after a status update."""

    task = collection.find_one({
        "task_id": task_id
    })

    return serialize_task(task)


def get_task(task_id: str):
    """Retrieve a task using its unique task ID."""

    _, collection = get_task_collection()

    task = collection.find_one({
        "task_id": task_id
    })

    return serialize_task(task)


# ============================================================
# TASK CREATION
# ============================================================

def create_task(
    task_type: str,
    description: str,
    company_symbol: Optional[str] = None,
    document_id: Optional[str] = None,
    document_url: Optional[str] = None,
    source_module: Optional[str] = None,
    research_record_id: Optional[str] = None,
    metadata: Optional[dict] = None,
    max_retries: int = 3,
):
    """Create a new task with PENDING status."""

    if not task_type or not task_type.strip():
        raise ValueError("task_type cannot be empty.")

    if not description or not description.strip():
        raise ValueError("description cannot be empty.")

    if max_retries < 0:
        raise ValueError("max_retries cannot be negative.")

    if metadata is not None and not isinstance(metadata, dict):
        raise TypeError("metadata must be a dictionary.")

    _, collection = get_task_collection()

    task_id = str(uuid4())

    now = utc_now()

    task = {
        "task_id": task_id,
        "module_version": MODULE_VERSION,

        "task_type": task_type.strip(),
        "description": description.strip(),

        "company_symbol": (
            company_symbol.strip().upper()
            if company_symbol else None
        ),

        "document_id": document_id,
        "document_url": document_url,
        "source_module": source_module,
        "research_record_id": research_record_id,

        "status": "pending",

        "retry_count": 0,
        "attempt_count": 0,
        "max_retries": max_retries,

        "created_at": now,
        "updated_at": now,

        "started_at": None,
        "current_attempt_started_at": None,
        "completed_at": None,
        "failed_at": None,

        "duration_seconds": None,

        "last_error": None,
        "result_summary": None,

        "metadata": metadata or {},

        "events": [
            {
                "event": "task_created",
                "status": "pending",
                "timestamp": now,
                "details": "Task created successfully."
            }
        ]
    }

    collection.insert_one(task)

    return task_id


# ============================================================
# TASK START
# ============================================================

def start_task(task_id: str):
    """Move a PENDING task to RUNNING."""

    _, collection = get_task_collection()

    task = collection.find_one({
        "task_id": task_id
    })

    if not task:
        raise ValueError(f"Task not found: {task_id}")

    if task["status"] != "pending":
        raise ValueError(
            f"Cannot start task in '{task['status']}' status."
        )

    now = utc_now()

    result = collection.update_one(
        {
            "task_id": task_id,
            "status": "pending"
        },
        {
            "$set": {
                "status": "running",
                "updated_at": now,
                "current_attempt_started_at": now,
                "started_at": task.get("started_at") or now,
            },
            "$inc": {
                "attempt_count": 1
            },
            "$push": {
                "events": {
                    "event": "task_started",
                    "status": "running",
                    "timestamp": now,
                    "details": "Task execution started."
                }
            }
        }
    )

    if result.modified_count != 1:
        raise RuntimeError(
            "Task status changed before it could be started."
        )

    return get_task_after_update(collection, task_id)


# ============================================================
# TASK COMPLETION
# ============================================================

def complete_task(
    task_id: str,
    result_summary: Optional[str] = None
):
    """Mark a RUNNING task as COMPLETED."""

    _, collection = get_task_collection()

    task = collection.find_one({
        "task_id": task_id
    })

    if not task:
        raise ValueError(f"Task not found: {task_id}")

    if task["status"] != "running":
        raise ValueError(
            f"Cannot complete task in '{task['status']}' status."
        )

    now = utc_now()

    attempt_start = task.get(
        "current_attempt_started_at"
    )

    duration = calculate_duration(
        attempt_start,
        now
    )

    result = collection.update_one(
        {
            "task_id": task_id,
            "status": "running"
        },
        {
            "$set": {
                "status": "completed",
                "updated_at": now,
                "completed_at": now,
                "duration_seconds": duration,
                "result_summary": result_summary,
                "current_attempt_started_at": None,
            },
            "$push": {
                "events": {
                    "event": "task_completed",
                    "status": "completed",
                    "timestamp": now,
                    "details": result_summary or "Task completed."
                }
            }
        }
    )

    if result.modified_count != 1:
        raise RuntimeError(
            "Task status changed before completion."
        )

    return get_task_after_update(collection, task_id)


# ============================================================
# TASK FAILURE
# ============================================================

def fail_task(task_id: str, error_message: str):
    """Mark a RUNNING task as FAILED and preserve the error."""

    if not error_message or not error_message.strip():
        raise ValueError("An error message is required.")

    _, collection = get_task_collection()

    task = collection.find_one({
        "task_id": task_id
    })

    if not task:
        raise ValueError(f"Task not found: {task_id}")

    if task["status"] != "running":
        raise ValueError(
            f"Cannot fail task in '{task['status']}' status."
        )

    now = utc_now()

    attempt_start = task.get(
        "current_attempt_started_at"
    )

    duration = calculate_duration(
        attempt_start,
        now
    )

    result = collection.update_one(
        {
            "task_id": task_id,
            "status": "running"
        },
        {
            "$set": {
                "status": "failed",
                "updated_at": now,
                "failed_at": now,
                "duration_seconds": duration,
                "last_error": error_message.strip(),
                "current_attempt_started_at": None,
            },
            "$push": {
                "events": {
                    "event": "task_failed",
                    "status": "failed",
                    "timestamp": now,
                    "details": error_message.strip()
                }
            }
        }
    )

    if result.modified_count != 1:
        raise RuntimeError(
            "Task status changed before failure could be recorded."
        )

    return get_task_after_update(collection, task_id)


# ============================================================
# TASK RETRY
# ============================================================

def retry_task(task_id: str):
    """Move a FAILED task back to PENDING."""

    _, collection = get_task_collection()

    task = collection.find_one({
        "task_id": task_id
    })

    if not task:
        raise ValueError(f"Task not found: {task_id}")

    if task["status"] != "failed":
        raise ValueError(
            f"Only failed tasks can be retried. "
            f"Current status: {task['status']}"
        )

    if task["retry_count"] >= task["max_retries"]:
        raise ValueError(
            f"Retry limit reached: {task['max_retries']}"
        )

    now = utc_now()

    result = collection.update_one(
        {
            "task_id": task_id,
            "status": "failed",
            "retry_count": task["retry_count"]
        },
        {
            "$set": {
                "status": "pending",
                "updated_at": now,
                "current_attempt_started_at": None,
            },
            "$inc": {
                "retry_count": 1
            },
            "$push": {
                "events": {
                    "event": "task_retry_scheduled",
                    "status": "pending",
                    "timestamp": now,
                    "details": "Task returned to pending for retry."
                }
            }
        }
    )

    if result.modified_count != 1:
        raise RuntimeError(
            "Task status changed before retry could be scheduled."
        )

    return get_task_after_update(collection, task_id)


# ============================================================
# TASK LISTING
# ============================================================

def list_tasks(
    status: Optional[str] = None,
    company_symbol: Optional[str] = None,
    task_type: Optional[str] = None,
    limit: int = 50,
):
    """List tasks using optional filters."""

    if status and status not in VALID_STATUSES:
        raise ValueError(f"Invalid task status: {status}")

    if limit < 1:
        raise ValueError("limit must be at least 1.")

    filters = {}

    if status:
        filters["status"] = status

    if company_symbol:
        filters["company_symbol"] = company_symbol.upper()

    if task_type:
        filters["task_type"] = task_type

    _, collection = get_task_collection()

    tasks = list(
        collection.find(filters)
        .sort("created_at", -1)
        .limit(limit)
    )

    return [
        serialize_task(task)
        for task in tasks
    ]


# ============================================================
# TASK SUMMARY
# ============================================================

def get_task_summary():
    """Return task counts grouped by lifecycle status."""

    _, collection = get_task_collection()

    summary = {
        "total": collection.count_documents({}),

        "pending": collection.count_documents({
            "status": "pending"
        }),

        "running": collection.count_documents({
            "status": "running"
        }),

        "completed": collection.count_documents({
            "status": "completed"
        }),

        "failed": collection.count_documents({
            "status": "failed"
        }),
    }

    return summary


# ============================================================
# SELF TEST
# ============================================================

def run_self_test():
    """
    Verify the complete task lifecycle:

    pending -> running -> failed -> pending
    -> running -> completed

    The completed test task remains in MongoDB.
    """

    print("\nCOMPANY LENS — AGENT TASK LEDGER SELF TEST")
    print("=" * 55)

    task_id = create_task(
        task_type="system_self_test",
        description="Verify task lifecycle and retry functionality.",
        company_symbol="RELIANCE",
        source_module="intelligence.agent_task_ledger",
        metadata={
            "test": True,
            "test_version": MODULE_VERSION
        },
        max_retries=2,
    )

    print(f"\nTask created: {task_id}")

    task = get_task(task_id)

    assert task["status"] == "pending"

    print("PASS: Task created with PENDING status.")

    task = start_task(task_id)

    assert task["status"] == "running"
    assert task["attempt_count"] == 1

    print("PASS: Task moved to RUNNING.")

    task = fail_task(
        task_id,
        "Intentional self-test failure."
    )

    assert task["status"] == "failed"

    assert (
        task["last_error"]
        == "Intentional self-test failure."
    )

    assert task["duration_seconds"] is not None

    print("PASS: Failure and error details recorded.")
    print("PASS: Failure duration calculated.")

    task = retry_task(task_id)

    assert task["status"] == "pending"
    assert task["retry_count"] == 1

    print("PASS: Failed task returned to PENDING.")

    task = start_task(task_id)

    assert task["status"] == "running"
    assert task["attempt_count"] == 2

    print("PASS: Retry execution started.")

    task = complete_task(
        task_id,
        "Agent Task Ledger self-test completed successfully."
    )

    assert task["status"] == "completed"
    assert task["attempt_count"] == 2
    assert task["retry_count"] == 1
    assert len(task["events"]) == 6
    assert task["duration_seconds"] is not None

    print("PASS: Task marked COMPLETED.")
    print("PASS: Attempt count and event history verified.")
    print("PASS: Completion duration calculated.")

    print("\nFINAL TASK")
    print(f"Task ID: {task_id}")
    print(f"Status: {task['status']}")
    print(f"Attempts: {task['attempt_count']}")
    print(f"Retries: {task['retry_count']}")
    print(f"Events: {len(task['events'])}")
    print(f"Duration: {task['duration_seconds']} seconds")

    print("\nTASK LEDGER SUMMARY")

    summary = get_task_summary()

    for key, value in summary.items():
        print(f"{key.title()}: {value}")

    print("\n" + "=" * 55)
    print("AGENT TASK LEDGER SELF TEST PASSED")


# ============================================================
# ENTRY POINT
# ============================================================

def main():

    import sys

    try:

        if "--self-test" in sys.argv:
            run_self_test()
            return

        print("\nCOMPANY LENS — AGENT TASK LEDGER")
        print(f"Module version: {MODULE_VERSION}")

        _, collection = get_task_collection()

        print(f"Collection: {COLLECTION_NAME}")
        print("MongoDB indexes initialized successfully.")
        print("Shared MongoDB connection: active")

        print("\nCurrent task summary:")

        for key, value in get_task_summary().items():
            print(f"{key.title()}: {value}")

        print("\nStatus: READY")

    finally:
        close_task_ledger_connection()


if __name__ == "__main__":
    main()
