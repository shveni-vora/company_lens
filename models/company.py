
from datetime import datetime, timezone


def create_company_document(
    company_name,
    symbol,
    sector="Unknown",
    industry="Unknown",
    cin=None,
    bse_code=None,
    website=None
):
    """
    Creates a standardized company document
    for storage in MongoDB.
    """

    now = datetime.now(timezone.utc)

    return {
        "company_name": company_name.strip(),
        "symbol": symbol.strip().upper(),
        "sector": sector,
        "industry": industry,
        "cin": cin,
        "bse_code": bse_code,
        "website": website,
        "registry_status": "active",
        "created_at": now,
        "updated_at": now
    }


def validate_company(company):
    required_fields = ["company_name", "symbol"]

    for field in required_fields:
        if not company.get(field):
            raise ValueError(f"Missing required field: {field}")

    return True
