"""Shared project-scope helpers for the 57-company Company Lens submission.

The source registry remains intact. The final project cohort is derived from
companies that have entered the download/extraction pipeline, capped at the
first 57 symbols in stable alphabetical order. If stage metadata is unavailable
(e.g. on a clean installation), the first 57 registered companies are used.
"""
from __future__ import annotations

PROJECT_COMPANY_LIMIT = 57
PROJECT_SCOPE_ID = "company_lens_57_company_cohort"


def get_project_companies(db):
    """Return the stable 57-company project cohort without altering MongoDB."""
    staged_query = {
        "$or": [
            {"nifty100_pipeline.download_status": {"$exists": True}},
            {"nifty100_pipeline.extraction_status": {"$exists": True}},
        ]
    }
    projection = {
        "_id": 0,
        "symbol": 1,
        "company_name": 1,
        "industry": 1,
        "sector": 1,
        "nifty100_pipeline": 1,
    }
    staged = list(
        db.companies.find(staged_query, projection).sort("symbol", 1)
        .limit(PROJECT_COMPANY_LIMIT)
    )
    if len(staged) == PROJECT_COMPANY_LIMIT:
        return staged

    # On an incomplete/stale stage inventory, prefer the actual staged
    # companies and fill the remaining slots from the stable registry order.
    if staged:
        seen = {item.get("symbol") for item in staged}
        remaining = list(
            db.companies.find(
                {"symbol": {"$nin": list(seen)}},
                projection,
            ).sort("symbol", 1).limit(PROJECT_COMPANY_LIMIT - len(staged))
        )
        return (staged + remaining)[:PROJECT_COMPANY_LIMIT]

    return list(
        db.companies.find({}, projection)
        .sort("symbol", 1)
        .limit(PROJECT_COMPANY_LIMIT)
    )


def get_project_symbols(db):
    return [
        item["symbol"]
        for item in get_project_companies(db)
        if isinstance(item.get("symbol"), str) and item["symbol"].strip()
    ]


def project_company_filter(db, field="company_symbol"):
    """Mongo filter restricting a company-owned collection to the cohort."""
    return {field: {"$in": get_project_symbols(db)}}
