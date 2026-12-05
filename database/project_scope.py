"""Stable 57-company cohort definition for the Company Lens final project.

The symbols below are the first 57 companies selected by the original
alphabetically sorted batch run, which reached KOTAKBANK before the Atlas
write-quota stop. The complete 100-company registry remains untouched.
"""
PROJECT_COMPANY_LIMIT = 57
PROJECT_SCOPE_ID = "company_lens_57_company_cohort"

PROJECT_COMPANY_SYMBOLS = (
    "ABB",
    "ADANIENSOL",
    "ADANIENT",
    "ADANIGREEN",
    "ADANIPORTS",
    "ADANIPOWER",
    "AMBUJACEM",
    "APOLLOHOSP",
    "ASIANPAINT",
    "AXISBANK",
    "BAJAJ-AUTO",
    "BAJAJFINSV",
    "BAJAJHLDNG",
    "BAJFINANCE",
    "BANKBARODA",
    "BEL",
    "BHARTIARTL",
    "BOSCHLTD",
    "BPCL",
    "BRITANNIA",
    "BSE",
    "CANBK",
    "CGPOWER",
    "CHOLAFIN",
    "CIPLA",
    "COALINDIA",
    "CUMMINSIND",
    "DIVISLAB",
    "DLF",
    "DMART",
    "DRREDDY",
    "EICHERMOT",
    "ENRIN",
    "ETERNAL",
    "GAIL",
    "GODREJCP",
    "GRASIM",
    "HAL",
    "HCLTECH",
    "HDFCAMC",
    "HDFCBANK",
    "HDFCLIFE",
    "HINDALCO",
    "HINDUNILVR",
    "HINDZINC",
    "HYUNDAI",
    "ICICIBANK",
    "IDEA",
    "INDIGO",
    "INFY",
    "IOC",
    "IRFC",
    "ITC",
    "JINDALSTEL",
    "JIOFIN",
    "JSWSTEEL",
    "KOTAKBANK",
)


def get_project_companies(db):
    """Return only the explicitly frozen cohort members found in MongoDB."""
    projection = {
        "_id": 0,
        "symbol": 1,
        "company_name": 1,
        "industry": 1,
        "sector": 1,
        "nifty100_pipeline": 1,
    }
    records = list(
        db.companies.find(
            {"symbol": {"$in": list(PROJECT_COMPANY_SYMBOLS)}},
            projection,
        )
    )
    by_symbol = {
        item.get("symbol"): item
        for item in records
        if item.get("symbol")
    }
    # Preserve the original batch selection order. Missing registry members
    # remain missing and are reported by the acceptance audit; no substitute
    # company is silently added.
    return [
        by_symbol[symbol]
        for symbol in PROJECT_COMPANY_SYMBOLS
        if symbol in by_symbol
    ]


def get_project_symbols(db):
    return [
        item["symbol"]
        for item in get_project_companies(db)
        if isinstance(item.get("symbol"), str) and item["symbol"].strip()
    ]


def project_company_filter(db, field="company_symbol"):
    """Mongo filter restricting a company-owned collection to the cohort."""
    return {field: {"$in": get_project_symbols(db)}}
