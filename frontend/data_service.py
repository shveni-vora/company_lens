"""
Company Lens — MongoDB Data Service
Version: 2.0.0

All company-level dashboard queries are restricted to the final 57-company
project cohort. The 100-company registry is preserved in MongoDB.
"""
from datetime import datetime, timezone
from pathlib import Path

from database.mongodb import connect_to_mongodb
from database.project_scope import (
    PROJECT_SCOPE_ID,
    get_project_companies,
    get_project_symbols,
)

MODULE_VERSION = "2.0.0"


def get_database_connection():
    return connect_to_mongodb()


def _local_file_exists(path_value):
    if not isinstance(path_value, str) or not path_value.strip():
        return False
    try:
        return Path(path_value).is_file()
    except (OSError, TypeError, ValueError):
        return False


def safe_count(collection, query=None):
    """Count matching records without disguising database errors as zero."""
    return collection.count_documents(query or {})


def has_complete_page_archive(page_numbers, expected_page_count):
    """Check that persisted PDF pages form a complete 1-based sequence."""
    if not isinstance(expected_page_count, int) or expected_page_count <= 0:
        return False
    try:
        actual = sorted(int(number) for number in page_numbers if number is not None)
    except (TypeError, ValueError):
        return False
    return actual == list(range(1, expected_page_count + 1))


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
    required_status=None,
    analysis_version=None,
):
    query = {identifier_field: report_type}
    if symbol:
        query["company_symbol"] = symbol
        if report_type in {
            "financial_performance",
            "financial_anomaly_detection",
            "strategic_change_tracker",
        }:
            query["scope"] = PROJECT_SCOPE_ID
    elif report_type in {
        "cross_company_opportunity_radar",
        "company_intelligence_scorecard",
        "evidence_graph",
    }:
        query["scope"] = PROJECT_SCOPE_ID
    if required_status:
        query["report_status"] = required_status
    if analysis_version:
        query["analysis_version"] = analysis_version
    return db.intelligence_reports.find_one(
        query,
        sort=[("generated_at", -1), ("created_at", -1)],
    )


def get_financial_performance_report(db, symbol):
    if not symbol:
        return None
    report = get_latest_report(
        db, "financial_performance", symbol,
        identifier_field="analysis_type",
        required_status="generated",
        analysis_version="2.0.0",
    )
    if report is not None:
        return report

    # Read-only fallback: build from validated records when the persisted
    # report has not yet been refreshed. No MongoDB writes are performed.
    from intelligence.generalized_financial_intelligence import build_company_analysis
    return build_company_analysis(db, symbol)


def get_anomaly_report(db, symbol):
    if not symbol:
        return None
    report = get_latest_report(
        db, "financial_anomaly_detection", symbol,
        required_status="completed",
        analysis_version="2.0.0",
    )
    if report is not None:
        return report

    # Keep anomaly screening available without requiring a persisted report.
    from intelligence.generalized_financial_anomaly_detector import build_anomaly_report
    performance = get_financial_performance_report(db, symbol)
    return build_anomaly_report(performance)


def get_strategic_report(db, symbol):
    return get_latest_report(
        db, "strategic_change_tracker", symbol,
        required_status="completed",
        analysis_version="1.4.0",
    )


def get_strategic_coverage(db, symbol):
    """Explain strategic-report coverage without inventing findings."""
    symbols = get_project_symbols(db)
    annual_reports = list(
        db.filings.find(
            {
                "company_symbol": symbol,
                "filing_type": "annual_report",
                "extraction_status": "completed",
                "sha256": {"$type": "string", "$ne": ""},
                "page_count": {"$type": "number", "$gt": 0},
            },
            {"_id": 0, "sha256": 1, "page_count": 1},
        )
    )
    complete_annual_hashes = set()
    for filing in annual_reports:
        document_hash = filing.get("sha256")
        expected_pages = filing.get("page_count")
        page_numbers = db.document_pages.distinct(
            "page_number",
            {
                "company_symbol": symbol,
                "document_sha256": document_hash,
            },
        )
        if has_complete_page_archive(page_numbers, expected_pages):
            complete_annual_hashes.add(document_hash)
    extracted_annual_reports = len(complete_annual_hashes)
    report_query = {
        "company_symbol": symbol,
        "report_type": "strategic_change_tracker",
        "report_status": "completed",
        "analysis_version": "1.4.0",
        "scope": PROJECT_SCOPE_ID,
    }
    return {
        "cohort_companies": len(symbols),
        "company_annual_reports_extracted": extracted_annual_reports,
        "company_strategic_reports": safe_count(db.intelligence_reports, report_query),
        "cohort_strategic_reports": safe_count(
            db.intelligence_reports,
            {
                "company_symbol": {"$in": symbols},
                "report_type": "strategic_change_tracker",
                "report_status": "completed",
                "analysis_version": "1.4.0",
                "scope": PROJECT_SCOPE_ID,
            },
        ),
    }


def get_financial_coverage(db, symbol):
    """Return complete status coverage for financial candidates and evidence."""
    if symbol not in set(get_project_symbols(db)):
        return {
            "total_candidates": 0, "validated_records": 0,
            "pending_records": 0, "pending_review_records": 0,
            "rejected_records": 0, "other_status_records": 0,
            "extracted_pages": 0, "extracted_evidence": 0,
            "validated_evidence": 0, "pending_evidence": 0,
            "rejected_evidence": 0,
        }

    scope = {"company_symbol": symbol}
    active = {**scope, "superseded_at": {"$exists": False}}
    total = safe_count(db.financial_data, active)
    validated = safe_count(db.financial_data, {
        **active, "validation_status": "validated",
    })
    pending_review = safe_count(db.financial_data, {
        **active, "validation_status": "pending_review",
    })
    pending = safe_count(db.financial_data, {
        **active, "validation_status": "pending",
    })
    rejected = safe_count(db.financial_data, {
        **active, "validation_status": "rejected",
    })
    evidence_total = safe_count(db.extracted_evidence, scope)
    return {
        "total_candidates": total,
        "validated_records": validated,
        "pending_records": pending,
        "pending_review_records": pending_review,
        "rejected_records": rejected,
        "other_status_records": max(0, total - validated - pending - pending_review - rejected),
        "extracted_pages": safe_count(db.document_pages, scope),
        "extracted_evidence": evidence_total,
        "validated_evidence": safe_count(db.extracted_evidence, {
            **scope, "validation_status": "validated",
            "superseded_at": {"$exists": False},
        }),
        "pending_evidence": safe_count(db.extracted_evidence, {
            **scope, "validation_status": {"$in": ["pending", "pending_review"]},
        }),
        "rejected_evidence": safe_count(db.extracted_evidence, {
            **scope, "validation_status": "rejected",
        }),
    }


def get_financial_extraction_preview(db, symbol, max_examples=100):
    """Run the conservative extractor against one company without writing data."""
    if symbol not in set(get_project_symbols(db)):
        raise ValueError(f"{symbol} is outside the configured 57-company cohort.")

    # Reuse the production parser, but avoid its database sort: preview is
    # read-only and should not require a memory-intensive server-side sort.
    from pipeline.generalized_financial_extractor import parse_candidate_page

    query = {
        "company_symbol": symbol,
        "page_text": {"$type": "string"},
        "document_sha256": {"$type": "string"},
    }
    projection = {
        "_id": 0, "company_symbol": 1, "document_sha256": 1,
        "document_url": 1, "page_number": 1, "page_text": 1,
    }
    outcomes = {}
    examples = []
    pages_scanned = 0
    candidate_count = 0
    cursor = db.document_pages.find(query, projection).batch_size(500)

    for page in cursor:
        pages_scanned += 1
        candidates, status = parse_candidate_page(page)
        outcomes[status] = outcomes.get(status, 0) + 1
        candidate_count += len(candidates)
        if len(examples) < max_examples:
            examples.extend(candidates[:max_examples - len(examples)])

    return {
        "company_symbol": symbol,
        "pages_scanned": pages_scanned,
        "candidate_count": candidate_count,
        "page_outcomes": outcomes,
        "examples": examples,
        "read_only": True,
    }


def get_opportunity_report(db):
    report = get_latest_report(
        db, "cross_company_opportunity_radar",
        required_status="completed",
        analysis_version="1.1.0",
    )
    if report is not None and report.get("project_scope", {}).get("registered_company_count") == len(get_project_symbols(db)):
        return report

    # Build a live 57-company coverage report in read-only mode.
    from intelligence.cross_company_opportunity_radar import generate_cross_company_radar
    return generate_cross_company_radar(db=db, persist=False)


def get_scorecard_report(db):
    # Keep the dashboard lookup aligned with the producer's version. A
    # hard-coded stale version silently forced a read-only rebuild on every
    # dashboard rerun and prevented the persisted report from being reused.
    from intelligence.company_intelligence_scorecard import (
        ANALYSIS_VERSION,
        generate_company_intelligence_scorecard,
    )

    report = get_latest_report(
        db, "company_intelligence_scorecard",
        required_status="completed",
        analysis_version=ANALYSIS_VERSION,
    )
    expected = len(get_project_symbols(db))
    if report is not None and len(report.get("scorecards", [])) == expected:
        return report

    # Always return one honest status row per registered cohort company.
    return generate_company_intelligence_scorecard(db=db, persist=False)


def get_evidence_graph_report(db):
    report = get_latest_report(
        db, "evidence_graph",
        required_status="completed",
        analysis_version="1.2.0",
    )
    if report is not None and report.get("project_scope", {}).get("registered_company_count") == len(get_project_symbols(db)):
        return report

    # Generate the graph from existing source coverage and validated evidence.
    from intelligence.evidence_graph import generate_evidence_graph
    return generate_evidence_graph(db=db, persist=False)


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


def get_agent_tasks(db, symbol=None, limit=100):
    """Return cohort tasks, optionally narrowed to one selected company."""
    if symbol:
        query = _and_query(
            _scope_query(db),
            {"company_symbol": symbol},
        )
    else:
        query = {
            "$or": [
                _scope_query(db),
                {"company_symbol": {"$exists": False}},
                {"company_symbol": None},
            ]
        }
    return list(db.agent_tasks.find(query).sort("created_at", -1).limit(limit))


def get_task_status_counts(db, symbol=None):
    """Aggregate task states for the cohort or one selected company."""
    if symbol:
        query = _and_query(
            _scope_query(db),
            {"company_symbol": symbol},
        )
    else:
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
    downloaded_records = db.filings.find(
        {
            "company_symbol": {"$in": symbols},
            "document_status": "downloaded",
            "local_path": {"$type": "string", "$ne": ""},
            "sha256": {"$type": "string", "$ne": ""},
        },
        {"_id": 0, "company_symbol": 1, "local_path": 1},
    )
    downloaded = sorted({
        record["company_symbol"]
        for record in downloaded_records
        if record.get("company_symbol")
        and _local_file_exists(record.get("local_path"))
    })
    # Page records are authoritative evidence that extraction produced output.
    # Filing status can be stale or unset after successful page extraction.
    processed = sorted(
        set(db.document_pages.distinct(
            "company_symbol",
            {"company_symbol": {"$in": symbols}},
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


def get_cohort_intelligence_coverage(db):
    """Aggregate actual intelligence coverage for each of the 57 companies."""
    symbols = get_project_symbols(db)

    def grouped_counts(collection, query):
        return {
            item["_id"]: item["count"]
            for item in collection.aggregate([
                {"$match": query},
                {"$group": {"_id": "$company_symbol", "count": {"$sum": 1}}},
            ])
            if item.get("_id")
        }

    financial = grouped_counts(
        db.financial_data,
        {
            "company_symbol": {"$in": symbols},
            "validation_status": "validated",
            "superseded_at": {"$exists": False},
        },
    )
    performance = grouped_counts(
        db.intelligence_reports,
        {
            "company_symbol": {"$in": symbols},
            "analysis_type": "financial_performance",
            "report_status": "generated",
            "analysis_version": "2.0.0",
            "scope": PROJECT_SCOPE_ID,
        },
    )
    anomalies = grouped_counts(
        db.intelligence_reports,
        {
            "company_symbol": {"$in": symbols},
            "report_type": "financial_anomaly_detection",
            "report_status": "completed",
            "analysis_version": "2.0.0",
            "scope": PROJECT_SCOPE_ID,
        },
    )
    strategic = grouped_counts(
        db.intelligence_reports,
        {
            "company_symbol": {"$in": symbols},
            "report_type": "strategic_change_tracker",
            "report_status": "completed",
            "analysis_version": "1.4.0",
            "scope": PROJECT_SCOPE_ID,
        },
    )

    return {
        symbol: {
            "validated_financial_records": financial.get(symbol, 0),
            "financial_performance_reports": performance.get(symbol, 0),
            "anomaly_reports": anomalies.get(symbol, 0),
            "strategic_reports": strategic.get(symbol, 0),
        }
        for symbol in symbols
    }



def get_frontend_data_snapshot(db, symbol=None, limit=100):
    """Return bounded, read-only operational records for frontend workspaces.

    This intentionally includes pending/rejected records as well as validated
    records so modules can explain their current data coverage without
    presenting unvalidated data as confirmed intelligence.
    """
    symbols = get_project_symbols(db)
    company_query = {"company_symbol": {"$in": symbols}}
    if symbol and symbol in set(symbols):
        company_query = {"company_symbol": symbol}

    def fetch(collection, projection, cap):
        return list(collection.find(company_query, projection).limit(cap))

    filings = fetch(
        db.filings,
        {
            "_id": 0, "company_symbol": 1, "filing_title": 1,
            "filing_type": 1, "financial_year": 1, "quarter_end_date": 1,
            "document_status": 1, "extraction_status": 1,
            "page_count": 1, "pages_extracted": 1, "document_url": 1,
            "discovered_at": 1, "local_path": 1,
        },
        min(limit, 100),
    )
    financial_records = fetch(
        db.financial_data,
        {
            "_id": 0, "company_symbol": 1, "metric": 1, "metric_value": 1,
            "unit": 1, "period_label": 1, "consolidation": 1,
            "validation_status": 1, "page_number": 1,
            "document_url": 1, "source_excerpt": 1, "created_at": 1,
        },
        min(limit, 150),
    )
    pages = fetch(
        db.document_pages,
        {
            "_id": 0, "company_symbol": 1, "document_sha256": 1,
            "document_url": 1, "page_number": 1, "page_text": 1,
        },
        min(limit, 30),
    )
    evidence = fetch(
        db.extracted_evidence,
        {
            "_id": 0, "company_symbol": 1, "metric": 1, "metric_value": 1,
            "unit": 1, "period_label": 1, "validation_status": 1,
            "page_number": 1, "document_sha256": 1, "source_url": 1,
            "source_excerpt": 1,
        },
        min(limit, 150),
    )

    report_query = {
        "$or": [
            company_query,
            {"scope": PROJECT_SCOPE_ID},
            {"project_scope.scope_id": PROJECT_SCOPE_ID},
        ]
    }
    reports = list(
        db.intelligence_reports.find(
            report_query,
            {
                "_id": 0, "company_symbol": 1, "report_type": 1,
                "analysis_type": 1, "report_status": 1,
                "analysis_version": 1, "generated_at": 1,
                "created_at": 1, "overall_status": 1,
                "scope": 1,
            },
        ).limit(min(limit, 100))
    )
    task_query = {
        "$or": [
            company_query,
            {"company_symbol": {"$exists": False}},
            {"company_symbol": None},
        ]
    }
    tasks = list(
        db.agent_tasks.find(
            task_query,
            {
                "_id": 0, "task_id": 1, "task_type": 1,
                "company_symbol": 1, "status": 1,
                "source_module": 1, "created_at": 1,
                "description": 1, "attempt_count": 1,
            },
        ).limit(min(limit, 100))
    )

    return {
        "counts": {
            "filings": safe_count(db.filings, company_query),
            "financial_records": safe_count(db.financial_data, company_query),
            "document_pages": safe_count(db.document_pages, company_query),
            "evidence_records": safe_count(db.extracted_evidence, company_query),
            "intelligence_reports": safe_count(db.intelligence_reports, report_query),
            "agent_tasks": safe_count(db.agent_tasks, task_query),
        },
        "filings": filings,
        "financial_records": financial_records,
        "document_pages": pages,
        "evidence_records": evidence,
        "intelligence_reports": reports,
        "agent_tasks": tasks,
        "company_symbol": symbol,
        "cohort_size": len(symbols),
    }

def get_dashboard_data(db):
    return {
        "counts": get_collection_counts(db),
        "coverage": get_company_coverage(db),
        "task_status": get_task_status_counts(db),
        "recent_activity": get_recent_activity(db, 8),
        "companies": get_companies(db),
    }
