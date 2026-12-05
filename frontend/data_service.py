"""
Company Lens — MongoDB Data Service
Version: 2.0.0

All company-level dashboard queries are restricted to the final 57-company
project cohort. The 100-company registry is preserved in MongoDB.
"""
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from database.project_scope import (
    PROJECT_SCOPE_ID,
    get_project_companies,
    get_project_symbols,
)

MODULE_VERSION = "2.0.0"


def get_database_connection():
    return connect_to_mongodb()


def safe_count(collection, query=None):
    try:
        return collection.count_documents(query or {})
    except Exception:
        return 0


def _scope_query(db, field="company_symbol"):
    return {field: {"$in": get_project_symbols(db)}}


def _and_query(*queries):
    parts = [query for query in queries if query]
    if not parts:
        return {}
    if len(parts) == 1:
        return parts[0]
    return {"$and": parts}


def get_collection_counts(db):
    """Return collection counts for the 57-company project cohort."""
    symbols = get_project_symbols(db)
    company_query = {"symbol": {"$in": symbols}}
    scoped = {"company_symbol": {"$in": symbols}}
    names = {
        "companies": (db.companies, company_query),
        "filings": (db.filings, scoped),
        "financial_data": (db.financial_data, scoped),
        "extracted_evidence": (db.extracted_evidence, scoped),
        "document_pages": (db.document_pages, scoped),
        "research_queries": (
            db.research_queries,
            {"$or": [
                scoped,
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]},
        ),
        "research_sessions": (
            db.research_sessions,
            {"$or": [
                scoped,
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]},
        ),
        "intelligence_reports": (
            db.intelligence_reports,
            {"$or": [
                scoped,
                {"scope": PROJECT_SCOPE_ID},
                {"report_type": {"$in": [
                    "cross_company_opportunity_radar",
                    "company_intelligence_scorecard",
                    "evidence_graph",
                ]}, "scope": PROJECT_SCOPE_ID},
            ]},
        ),
        "agent_tasks": (
            db.agent_tasks,
            {"$or": [
                scoped,
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]},
        ),
    }
    return {
        name: safe_count(collection, query)
        for name, (collection, query) in names.items()
    }


def get_companies(db, search=""):
    symbols = get_project_symbols(db)
    scope = {"symbol": {"$in": symbols}}
    if search:
        term = str(search).strip()
        search_query = {"$or": [
            {"company_name": {"$regex": term, "$options": "i"}},
            {"symbol": {"$regex": term, "$options": "i"}},
            {"industry": {"$regex": term, "$options": "i"}},
            {"sector": {"$regex": term, "$options": "i"}},
        ]}
        query = _and_query(scope, search_query)
    else:
        query = scope
    return list(db.companies.find(query, {"_id": 0}).sort("company_name", 1))


def get_company(db, symbol):
    if symbol not in set(get_project_symbols(db)):
        return None
    return db.companies.find_one({"symbol": symbol})


def get_filings(db, symbol=None, limit=100):
    scope = _scope_query(db)
    query = _and_query(scope, {"company_symbol": symbol} if symbol else {})
    return list(
        db.filings.find(query, {"_id": 0})
        .sort("discovered_at", -1)
        .limit(limit)
    )


def get_validated_financial_data(db, symbol=None):
    scope = _scope_query(db)
    selected = {"company_symbol": symbol} if symbol else {}
    query = _and_query(
        scope,
        selected,
        {
            "validation_status": "validated",
            "superseded_at": {"$exists": False},
        },
    )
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
    elif report_type in {
        "cross_company_opportunity_radar",
        "company_intelligence_scorecard",
        "evidence_graph",
    }:
        query["scope"] = PROJECT_SCOPE_ID
    return db.intelligence_reports.find_one(
        query,
        sort=[("generated_at", -1), ("created_at", -1)],
    )


def get_financial_performance_report(db, symbol):
    return get_latest_report(
        db, "financial_performance", symbol,
        identifier_field="analysis_type",
    )


def get_anomaly_report(db, symbol):
    return get_latest_report(db, "financial_anomaly_detection", symbol)


def get_strategic_report(db, symbol):
    return get_latest_report(db, "strategic_change_tracker", symbol)


def get_opportunity_report(db):
    return get_latest_report(db, "cross_company_opportunity_radar")


def get_scorecard_report(db):
    return get_latest_report(db, "company_intelligence_scorecard")


def get_evidence_graph_report(db):
    return get_latest_report(db, "evidence_graph")


def get_research_records(db, symbol=None, limit=50):
    if symbol:
        query = _and_query(_scope_query(db), {"company_symbol": symbol})
    else:
        query = {
            "$or": [
                _scope_query(db),
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]
        }
    return list(
        db.research_queries.find(query)
        .sort("created_at", -1)
        .limit(limit)
    )


def get_research_sessions(db, symbol=None, limit=50):
    if symbol:
        query = _and_query(_scope_query(db), {"company_symbol": symbol})
    else:
        query = {
            "$or": [
                _scope_query(db),
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]
        }
    return list(
        db.research_sessions.find(query)
        .sort("updated_at", -1)
        .limit(limit)
    )


def get_agent_tasks(db, limit=100):
    query = {
        "$or": [
            _scope_query(db),
            {"company_symbol": {"$exists": False}},
            {"company_symbol": None},
        ]
    }
    return list(db.agent_tasks.find(query).sort("created_at", -1).limit(limit))


def get_task_status_counts(db):
    query = {
        "$or": [
            _scope_query(db),
            {"company_symbol": {"$exists": False}},
            {"company_symbol": None},
        ]
    }
    result = {}
    for item in db.agent_tasks.aggregate([
        {"$match": query},
        {"$group": {"_id": "$status", "count": {"$sum": 1}}},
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

    def sortable_date(value):
        if not isinstance(value, datetime):
            return 0.0
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.timestamp()

    activity.sort(key=lambda item: sortable_date(item.get("date")), reverse=True)
    return activity[:limit]


def get_evidence_records(db, symbol=None, limit=100):
    query = _and_query(
        _scope_query(db),
        {"company_symbol": symbol} if symbol else {},
        {
            "validation_status": "validated",
            "superseded_at": {"$exists": False},
        },
    )
    return list(
        db.extracted_evidence.find(query, {"_id": 0})
        .sort("page_number", 1)
        .limit(limit)
    )


def get_document_page(db, document_sha256, page_number, symbol=None):
    query = {
        "document_sha256": document_sha256,
        "page_number": page_number,
    }
    if symbol:
        query["company_symbol"] = symbol
    else:
        query.update(_scope_query(db))
    return db.document_pages.find_one(query)


def get_company_coverage(db):
    """Return document lifecycle coverage for exactly the project cohort."""
    companies = get_project_companies(db)
    symbols = [item["symbol"] for item in companies if item.get("symbol")]
    registered = len(symbols)
    discovered = sorted(
        set(db.filings.distinct(
            "company_symbol", {"company_symbol": {"$in": symbols}}
        ))
    )
    downloaded = sorted(
        set(db.filings.distinct(
            "company_symbol",
            {"company_symbol": {"$in": symbols}, "document_status": "downloaded"},
        ))
    )
    processed = sorted(
        set(db.filings.distinct(
            "company_symbol",
            {"company_symbol": {"$in": symbols}, "extraction_status": "completed"},
        ))
    )
    failed_downloads = set(db.filings.distinct(
        "company_symbol",
        {"company_symbol": {"$in": symbols}, "document_status": "download_failed"},
    ))
    failed_extractions = set(db.filings.distinct(
        "company_symbol",
        {"company_symbol": {"$in": symbols}, "extraction_status": "failed"},
    ))
    failed = sorted(failed_downloads | failed_extractions)
    return {
        "registered_companies": registered,
        "project_scope": PROJECT_SCOPE_ID,
        "companies_with_discovered_filings": len(discovered),
        "companies_with_downloaded_filings": len(downloaded),
        "companies_with_extracted_filings": len(processed),
        "companies_with_failures": len(failed),
        "companies_not_yet_discovered": max(0, registered - len(discovered)),
        "discovered_symbols": discovered,
        "downloaded_symbols": downloaded,
        "processed_symbols": processed,
        "failed_symbols": failed,
        "project_symbols": symbols,
    }


def get_dashboard_data(db):
    return {
        "counts": get_collection_counts(db),
        "coverage": get_company_coverage(db),
        "task_status": get_task_status_counts(db),
        "recent_activity": get_recent_activity(db, 8),
        "companies": get_companies(db),
    }
