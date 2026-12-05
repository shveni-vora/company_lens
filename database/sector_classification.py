"""Shared, deterministic industry-to-sector classification for Company Lens."""

SECTOR_CLASSIFICATION_VERSION = "1.0"

SECTOR_RULES = (
    (("bank", "financial", "insurance", "asset management", "capital market", "investment"), "Financials"),
    (("software", "information technology", "it services", "technology"), "Information Technology"),
    (("oil", "gas", "petroleum", "refining", "power", "electricity", "renewable energy"), "Energy & Utilities"),
    (("pharma", "healthcare", "hospital", "diagnostic", "biotechnology"), "Healthcare"),
    (("automobile", "auto components", "two wheel", "passenger cars"), "Automobiles"),
    (("telecom", "telecommunication"), "Communication Services"),
    (("fmcg", "fast moving consumer goods", "consumer staples", "food products", "personal care", "household products"), "Consumer Staples"),
    (("consumer durables", "consumer services", "retail", "e-commerce", "apparel", "textile", "hotel", "leisure", "tourism"), "Consumer Discretionary"),
    (("cement", "metals", "mining", "chemicals", "agrochem", "fertilizer", "steel", "paper", "building materials", "construction materials"), "Materials"),
    (("construction", "engineering", "capital goods", "industrial", "defence", "aerospace", "logistics", "shipping", "trading"), "Industrials"),
    (("real estate", "realty"), "Real Estate"),
    (("media", "entertainment"), "Communication Services"),
    (("diversified",), "Diversified"),
)


def classify_industry_sector(industry):
    """Return a broad sector for a known source industry label, else None."""
    value = " ".join(str(industry or "").strip().lower().split())
    if not value:
        return None
    # In this cohort, generic Services covers port and passenger-airline
    # businesses; both are grouped under Industrials in this broad taxonomy.
    if value == "services":
        return "Industrials"
    for terms, sector in SECTOR_RULES:
        if any(term in value for term in terms):
            return sector
    return None


def industry_sector_label(industry, stored_sector=None):
    """Prefer an explicit stored sector; otherwise derive it from industry."""
    if stored_sector is not None:
        stored = str(stored_sector).strip()
        if stored and stored.lower() not in {"unknown", "none", "n/a"}:
            return stored
    return classify_industry_sector(industry) or "Sector not classified"
