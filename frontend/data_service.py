"""
Company Lens — MongoDB Data Service
Version: 1.0.0
"""

from datetime import datetime
from typing import Any, Optional

from database.mongodb import connect_to_mongodb

MODULE_VERSION = "1.0.0"


def get_database_connection():
    """Open a MongoDB connection and return client and database."""
    return connect_to_mongodb()


def safe_count(collection, query=None):
    try:
        return collection.count_documents(query or {})
    except Exception:
        return 0


def get_collection_counts(db):
    """Return document counts for dashboard collections."""
    names = [
        "companies",
        "filings",
        "financial_data",
        "extracted_evidence",
        "document_pages",
        "research_queries",
        "research_sessions",
        "intelligence_reports",
        "agent_tasks",
    ]

    return {
        name: safe_count(db[name])
        for name in names
    }


def get_companies(db, search=""):
    query = {}

    if search:
        query = {
            "$or": [
                {"company_name": {"$regex": search, "$options": "i"}},
                {"symbol": {"$regex": search, "$options": "i"}},
                {"industry": {"$regex": search, "$options": "i"}},
            ]
        }

    return list(
        db.companies.find(query, {"_id": 0})
        .sort("company_name", 1)
    )


def get_company(db, symbol):
    return db.companies.find_one({"symbol": symbol})


def get_filings(db, symbol=None, limit=100):
    query = {}

    if symbol:
        query["company_symbol"] = symbol

    return list(
        db.filings.find(query, {"_id": 0})
        .sort("discovered_at", -1)
        .limit(limit)
    )


def get_validated_financial_data(db, symbol=None):
    query = {
        "validation_status": "validated",
        "superseded_at": {"$exists": False},
    }

    if symbol:
        query["company_symbol"] = symbol

    return list(
        db.financial_data.find(query, {"_id": 0})
        .sort([("period_label", 1), ("metric", 1)])
    )


def get_latest_report(
    db,
    report_type,
    symbol=None,
    identifier_field="report_type",
):
    query = {identifier_field: report_type}

    if symbol:
        query["company_symbol"] = symbol

    return db.intelligence_reports.find_one(
        query,
        sort=[("generated_at", -1), ("created_at", -1)],
    )


def get_financial_performance_report(db, symbol):
    return get_latest_report(
        db,
        "financial_performance",
        symbol,
        identifier_field="analysis_type",
    )


def get_anomaly_report(db, symbol):
    return get_latest_report(
        db,
        "financial_anomaly_detection",
        symbol,
    )


def get_strategic_report(db, symbol):
    return get_latest_report(
        db,
        "strategic_change_tracker",
        symbol,
    )


def get_opportunity_report(db):
    return get_latest_report(
        db,
        "cross_company_opportunity_radar",
    )


def get_scorecard_report(db):
    return get_latest_report(
        db,
        "company_intelligence_scorecard",
    )


def get_evidence_graph_report(db):
    return get_latest_report(
        db,
        "evidence_graph",
    )


def get_research_records(db, symbol=None, limit=50):
    query = {}

    if symbol:
        query["company_symbol"] = symbol

    return list(
        db.research_queries.find(query)
        .sort("created_at", -1)
        .limit(limit)
    )


def get_research_sessions(db, symbol=None, limit=50):
    query = {}

    if symbol:
        query["company_symbol"] = symbol

    return list(
        db.research_sessions.find(query)
        .sort("updated_at", -1)
        .limit(limit)
    )


def get_agent_tasks(db, limit=100):
    return list(
        db.agent_tasks.find()
        .sort("created_at", -1)
        .limit(limit)
    )


def get_task_status_counts(db):
    result = {}

    for item in db.agent_tasks.aggregate([
        {
            "$group": {
                "_id": "$status",
                "count": {"$sum": 1},
            }
        }
    ]):
        result[item["_id"] or "unknown"] = item["count"]

    return result


def get_recent_activity(db, limit=10):
    activity = []

    for filing in get_filings(db, limit=limit):
        activity.append({
            "type": "Filing",
            "company": filing.get("company_symbol", "—"),
            "description": filing.get("filing_title", "Document discovered"),
            "status": filing.get("document_status", "unknown"),
            "date": filing.get("discovered_at"),
        })

    for task in get_agent_tasks(db, limit=limit):
        activity.append({
            "type": "Agent task",
            "company": task.get("company_symbol", "—"),
            "description": task.get("description") or task.get("task_type", "Task"),
            "status": task.get("status", "unknown"),
            "date": task.get("created_at"),
        })

    activity.sort(
        key=lambda x: x.get("date") or datetime.min,
        reverse=True,
    )

    return activity[:limit]


def get_evidence_records(db, symbol=None, limit=100):
    query = {
        "validation_status": "validated",
        "superseded_at": {"$exists": False},
    }

    if symbol:
        query["company_symbol"] = symbol

    return list(
        db.extracted_evidence.find(query, {"_id": 0})
        .sort("page_number", 1)
        .limit(limit)
    )


def get_document_page(db, document_sha256, page_number):
    return db.document_pages.find_one({
        "document_sha256": document_sha256,
        "page_number": page_number,
    })


def get_company_coverage(db):
    """Return distinct-company coverage at each document lifecycle stage."""
    registered_symbols = set(db.companies.distinct(
        "symbol",
        {"nifty100_member": True},
    ))
    if not registered_symbols:
        registered_symbols = set(db.companies.distinct("symbol"))

    total = len(registered_symbols) or safe_count(db.companies)

    discovered = sorted(
        set(db.filings.distinct("company_symbol")) & registered_symbols
    )
    downloaded = sorted(
        set(db.filings.distinct(
            "company_symbol",
            {"document_status": "downloaded"},
        )) & registered_symbols
    )
    processed = sorted(
        set(db.filings.distinct(
            "company_symbol",
            {"extraction_status": "completed"},
        )) & registered_symbols
    )
    failed_downloads = set(db.filings.distinct(
        "company_symbol",
        {"document_status": "download_failed"},
    ))
    failed_extractions = set(db.filings.distinct(
        "company_symbol",
        {"extraction_status": "failed"},
    ))

    failed = sorted(
        (failed_downloads | failed_extractions) & registered_symbols
    )

    return {
        "registered_companies": total,
        "companies_with_discovered_filings": len(discovered),
        "companies_with_downloaded_filings": len(downloaded),
        "companies_with_extracted_filings": len(processed),
        "companies_with_failures": len(failed),
        "companies_not_yet_discovered": max(0, total - len(discovered)),
        "discovered_symbols": sorted(discovered),
        "downloaded_symbols": sorted(downloaded),
        "processed_symbols": sorted(processed),
        "failed_symbols": failed,
    }


def get_dashboard_data(db):
    """Build the overview data bundle."""
    counts = get_collection_counts(db)
    coverage = get_company_coverage(db)

    return {
        "counts": counts,
        "coverage": coverage,
        "task_status": get_task_status_counts(db),
        "recent_activity": get_recent_activity(db, 8),
        "companies": get_companies(db),
    }