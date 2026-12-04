
"""
Company Lens - Session Follow-up Memory
Version: 1.0.0

Purpose:
- Maintain persistent research-session context in MongoDB.
- Remember the company associated with a session.
- Store previous user questions and research responses.
- Track research topics and completed research record references.
- Resolve omitted company names from session context.
- Provide a compact context object for future research-engine integration.

This module stores context only. It does not generate answers,
retrieve new financial evidence, or make AI API calls.
"""

from datetime import datetime, timezone
from uuid import uuid4

from pymongo import ASCENDING, DESCENDING

from database.mongodb import connect_to_mongodb


MEMORY_VERSION = "1.0.0"
COLLECTION_NAME = "research_sessions"
DEFAULT_TURN_LIMIT = 10


# ============================================================
# 1. GENERAL HELPERS
# ============================================================

def utc_now():
    """Return the current timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def clean_text(value):
    """Return a cleaned string or None."""

    if value is None:
        return None

    if not isinstance(value, str):
        value = str(value)

    value = value.strip()

    return value if value else None


def normalize_topics(topics):
    """Normalize topic names into a unique list."""

    if topics is None:
        return []

    if isinstance(topics, str):
        topics = [topics]

    if not isinstance(topics, (list, tuple, set)):
        return []

    normalized = []

    for topic in topics:
        cleaned = clean_text(topic)

        if cleaned:
            normalized.append(cleaned)

    return list(dict.fromkeys(normalized))


def normalize_session_id(session_id):
    """Validate and normalize a session ID."""

    session_id = clean_text(session_id)

    if not session_id:
        raise ValueError("A valid session_id is required.")

    return session_id


def normalize_company_symbol(symbol):
    """Normalize a company symbol for consistent lookup."""

    symbol = clean_text(symbol)

    if not symbol:
        return None

    return symbol.upper()


def normalize_research_record_id(record_id):
    """Convert a research record reference to a string."""

    if record_id is None:
        return None

    return str(record_id)


# ============================================================
# 2. COLLECTION AND INDEX INITIALIZATION
# ============================================================

def initialize_session_collection(db):
    """
    Create the session collection if necessary and establish
    indexes for session lookup and chronological retrieval.
    """

    collection = db[COLLECTION_NAME]

    collection.create_index(
        [("session_id", ASCENDING)],
        unique=True,
        name="unique_session_id"
    )

    collection.create_index(
        [("updated_at", DESCENDING)],
        name="session_updated_at"
    )

    collection.create_index(
        [("company_symbol", ASCENDING)],
        name="session_company_symbol"
    )

    return collection


# ============================================================
# 3. SESSION CREATION
# ============================================================

def create_session(
    company_symbol=None,
    company_name=None,
    session_title=None
):
    """
    Create a new persistent research session.

    Returns the generated session_id.

    Company details are optional. They can be established
    later when the first research question identifies a company.
    """

    symbol = normalize_company_symbol(company_symbol)
    name = clean_text(company_name)
    title = clean_text(session_title)

    session_id = str(uuid4())
    now = utc_now()

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        session_document = {
            "session_id": session_id,
            "memory_version": MEMORY_VERSION,
            "session_title": title,
            "company_symbol": symbol,
            "company_name": name,
            "turn_count": 0,
            "turns": [],
            "topics": [],
            "research_record_ids": [],
            "created_at": now,
            "updated_at": now,
            "status": "active",
        }

        collection.insert_one(session_document)

        return session_id

    finally:
        client.close()


# ============================================================
# 4. RETRIEVE SESSION
# ============================================================

def get_session(session_id):
    """Retrieve a session using its session_id."""

    session_id = normalize_session_id(session_id)

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        session = collection.find_one({
            "session_id": session_id
        })

        return session

    finally:
        client.close()


# ============================================================
# 5. UPDATE COMPANY CONTEXT
# ============================================================

def update_company_context(
    session_id,
    company_symbol,
    company_name=None
):
    """
    Set or update the company associated with a session.

    This should be called when a user explicitly names a
    company during a research session.
    """

    session_id = normalize_session_id(session_id)
    symbol = normalize_company_symbol(company_symbol)
    name = clean_text(company_name)

    if not symbol:
        raise ValueError(
            "company_symbol is required to update company context."
        )

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        update_fields = {
            "company_symbol": symbol,
            "updated_at": utc_now(),
        }

        if name:
            update_fields["company_name"] = name

        result = collection.update_one(
            {
                "session_id": session_id,
                "status": "active",
            },
            {
                "$set": update_fields
            }
        )

        if result.matched_count == 0:
            raise ValueError(
                "Active session not found. "
                "Check the session_id."
            )

        return get_session(session_id)

    finally:
        client.close()


# ============================================================
# 6. ADD A USER QUESTION
# ============================================================

def add_user_question(
    session_id,
    question,
    company_symbol=None,
    company_name=None,
    topics=None
):
    """
    Store a user question in the session.

    If the question explicitly identifies a company, the
    session company context is updated.

    If no company is supplied, the existing session company
    context is preserved.
    """

    session_id = normalize_session_id(session_id)
    question = clean_text(question)

    if not question:
        raise ValueError("A non-empty question is required.")

    explicit_symbol = normalize_company_symbol(
        company_symbol
    )

    explicit_name = clean_text(company_name)

    normalized_topics = normalize_topics(topics)

    now = utc_now()

    turn = {
        "turn_id": str(uuid4()),
        "role": "user",
        "content": question,
        "company_symbol": explicit_symbol,
        "topics": normalized_topics,
        "created_at": now,
    }

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        update_fields = {
            "updated_at": now,
        }

        if explicit_symbol:
            update_fields["company_symbol"] = explicit_symbol

        if explicit_name:
            update_fields["company_name"] = explicit_name

        result = collection.update_one(
            {
                "session_id": session_id,
                "status": "active",
            },
            {
                "$set": update_fields,
                "$push": {
                    "turns": turn,
                },
                "$inc": {
                    "turn_count": 1,
                },
                "$addToSet": {
                    "topics": {
                        "$each": normalized_topics
                    }
                },
            }
        )

        if result.matched_count == 0:
            raise ValueError(
                "Active session not found. "
                "Create a session before adding questions."
            )

        return turn["turn_id"]

    finally:
        client.close()


# ============================================================
# 7. ADD A RESEARCH RESPONSE
# ============================================================

def add_research_response(
    session_id,
    research_record,
    response_summary=None
):
    """
    Store a compact reference to a completed research result.

    The full research evidence remains in research_queries.
    This session stores a reference rather than duplicating
    the entire evidence payload.
    """

    session_id = normalize_session_id(session_id)

    if not isinstance(research_record, dict):
        raise ValueError(
            "research_record must be a dictionary."
        )

    research_record_id = normalize_research_record_id(
        research_record.get("_id")
    )

    if not research_record_id:
        raise ValueError(
            "Research record must contain its MongoDB _id."
        )

    company_symbol = normalize_company_symbol(
        research_record.get("company_symbol")
    )

    company_name = clean_text(
        research_record.get("company_name")
    )

    topics = research_record.get("topics", {})

    if not isinstance(topics, dict):
        topics = {}

    topic_names = []

    for key, value in topics.items():

        if isinstance(value, bool):
            if value:
                topic_names.append(key)

        elif isinstance(value, list):
            topic_names.extend(value)

        elif isinstance(value, str) and value.strip():
            topic_names.append(value)

    topic_names = normalize_topics(topic_names)

    question = clean_text(
        research_record.get("question")
    )

    summary = clean_text(response_summary)

    if not summary:
        summary = clean_text(
            research_record.get("answer")
        )

    if summary and len(summary) > 1200:
        summary = summary[:1200] + "..."

    now = utc_now()

    turn = {
        "turn_id": str(uuid4()),
        "role": "research",
        "content": summary,
        "question": question,
        "company_symbol": company_symbol,
        "research_record_id": research_record_id,
        "research_version": research_record.get(
            "research_version"
        ),
        "topics": topic_names,
        "evidence_count": research_record.get(
            "evidence_count",
            0
        ),
        "created_at": now,
    }

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        update_fields = {
            "updated_at": now,
        }

        if company_symbol:
            update_fields["company_symbol"] = company_symbol

        if company_name:
            update_fields["company_name"] = company_name

        result = collection.update_one(
            {
                "session_id": session_id,
                "status": "active",
            },
            {
                "$set": update_fields,
                "$push": {
                    "turns": turn,
                },
                "$inc": {
                    "turn_count": 1,
                },
                "$addToSet": {
                    "topics": {
                        "$each": topic_names
                    },
                    "research_record_ids": research_record_id,
                },
            }
        )

        if result.matched_count == 0:
            raise ValueError(
                "Active session not found. "
                "Create a session before adding research responses."
            )

        return turn["turn_id"]

    finally:
        client.close()


# ============================================================
# 8. BUILD FOLLOW-UP CONTEXT
# ============================================================

def build_session_context(
    session,
    turn_limit=DEFAULT_TURN_LIMIT
):
    """
    Build a compact context object for future research-engine use.

    This function does not make assumptions about a missing
    company. If the session has no company context, the result
    explicitly reports that fact.
    """

    if not isinstance(session, dict):
        raise ValueError("A valid session document is required.")

    turns = session.get("turns", [])

    if not isinstance(turns, list):
        turns = []

    try:
        turn_limit = int(turn_limit)
    except (TypeError, ValueError):
        turn_limit = DEFAULT_TURN_LIMIT

    turn_limit = max(1, min(turn_limit, 50))

    recent_turns = turns[-turn_limit:]

    previous_questions = [
        turn.get("content")
        for turn in recent_turns
        if (
            isinstance(turn, dict)
            and turn.get("role") == "user"
            and is_text_present(turn.get("content"))
        )
    ]

    previous_research = [
        {
            "question": turn.get("question"),
            "research_record_id": turn.get(
                "research_record_id"
            ),
            "research_version": turn.get(
                "research_version"
            ),
            "topics": turn.get("topics", []),
            "evidence_count": turn.get("evidence_count", 0),
        }
        for turn in recent_turns
        if (
            isinstance(turn, dict)
            and turn.get("role") == "research"
        )
    ]

    return {
        "session_id": session.get("session_id"),
        "memory_version": MEMORY_VERSION,
        "company_symbol": session.get("company_symbol"),
        "company_name": session.get("company_name"),
        "has_company_context": bool(
            session.get("company_symbol")
        ),
        "session_title": session.get("session_title"),
        "previous_questions": previous_questions,
        "previous_research": previous_research,
        "topics": session.get("topics", []),
        "research_record_ids": session.get(
            "research_record_ids",
            []
        ),
        "recent_turn_count": len(recent_turns),
        "total_turn_count": session.get("turn_count", 0),
        "updated_at": session.get("updated_at"),
    }


def is_text_present(value):
    return isinstance(value, str) and bool(value.strip())


# ============================================================
# 9. RESOLVE COMPANY FROM SESSION
# ============================================================

def resolve_company_context(
    session_id,
    explicit_company_symbol=None,
    explicit_company_name=None
):
    """
    Resolve the company for a new research question.

    Priority:
    1. Explicit company in the current question.
    2. Existing company stored in the session.

    No company is guessed if neither exists.
    """

    session_id = normalize_session_id(session_id)

    explicit_symbol = normalize_company_symbol(
        explicit_company_symbol
    )

    explicit_name = clean_text(
        explicit_company_name
    )

    if explicit_symbol:

        update_company_context(
            session_id=session_id,
            company_symbol=explicit_symbol,
            company_name=explicit_name,
        )

        return {
            "company_symbol": explicit_symbol,
            "company_name": explicit_name,
            "resolution_source": "explicit_current_question",
            "resolved": True,
        }

    session = get_session(session_id)

    if not session:
        raise ValueError("Session not found.")

    stored_symbol = session.get("company_symbol")
    stored_name = session.get("company_name")

    if stored_symbol:
        return {
            "company_symbol": stored_symbol,
            "company_name": stored_name,
            "resolution_source": "session_memory",
            "resolved": True,
        }

    return {
        "company_symbol": None,
        "company_name": None,
        "resolution_source": "unresolved",
        "resolved": False,
    }


# ============================================================
# 10. COMPLETE SESSION CONTEXT RETRIEVAL
# ============================================================

def get_session_context(
    session_id,
    turn_limit=DEFAULT_TURN_LIMIT
):
    """Retrieve and prepare session context."""

    session = get_session(session_id)

    if not session:
        raise ValueError("Session not found.")

    return build_session_context(
        session=session,
        turn_limit=turn_limit,
    )


# ============================================================
# 11. SESSION CLOSURE
# ============================================================

def close_session(session_id):
    """
    Mark a session as closed.

    Session history is retained in MongoDB.
    """

    session_id = normalize_session_id(session_id)

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        result = collection.update_one(
            {
                "session_id": session_id,
                "status": "active",
            },
            {
                "$set": {
                    "status": "closed",
                    "closed_at": utc_now(),
                    "updated_at": utc_now(),
                }
            }
        )

        return result.modified_count == 1

    finally:
        client.close()


# ============================================================
# 12. DATABASE STATUS
# ============================================================

def check_session_memory_status():
    """Initialize indexes and report session-memory status."""

    client, db = connect_to_mongodb()

    try:
        collection = initialize_session_collection(db)

        session_count = collection.count_documents({})

        active_count = collection.count_documents({
            "status": "active"
        })

        closed_count = collection.count_documents({
            "status": "closed"
        })

        return {
            "memory_version": MEMORY_VERSION,
            "collection": COLLECTION_NAME,
            "session_count": session_count,
            "active_sessions": active_count,
            "closed_sessions": closed_count,
            "status": "ready",
        }

    finally:
        client.close()


# ============================================================
# 13. DISPLAY STATUS
# ============================================================

def print_memory_status(status):

    print("\n" + "=" * 60)
    print("COMPANY LENS - SESSION FOLLOW-UP MEMORY")
    print("=" * 60)

    print("Memory version:", status["memory_version"])
    print("MongoDB collection:", status["collection"])
    print("Total sessions:", status["session_count"])
    print("Active sessions:", status["active_sessions"])
    print("Closed sessions:", status["closed_sessions"])
    print("Status:", status["status"].upper())

    print("\nSupported capabilities:")

    print("- Persistent research sessions")
    print("- Company context retention")
    print("- Previous question history")
    print("- Research record references")
    print("- Topic history")
    print("- Follow-up company resolution")
    print("- Session closure without deleting history")

    print("\nNo AI API calls are made by this module.")

    print("\n" + "=" * 60)
    print("SESSION MEMORY INITIALIZATION COMPLETED")
    print("=" * 60)


# ============================================================
# 14. COMMAND-LINE ENTRY POINT
# ============================================================

if __name__ == "__main__":

    print("\nInitializing Company Lens Session Memory...")

    status = check_session_memory_status()

    print_memory_status(status)
