
"""
Company Lens — Main Streamlit Application
Version: 1.1.0

Presentation refinement:
- Replaces raw JSON displays with readable structured layouts.
- Adds profitability indicator cards.
- Preserves all ten dashboard modules and existing data integrations.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st
import pandas as pd

from frontend.styles import apply_custom_styles

from frontend.data_service import (
    get_database_connection,
    get_dashboard_data,
    get_companies,
    get_company,
    get_filings,
    get_validated_financial_data,
    get_financial_performance_report,
    get_anomaly_report,
    get_strategic_report,
    get_opportunity_report,
    get_scorecard_report,
    get_evidence_graph_report,
    get_research_records,
    get_research_sessions,
    get_agent_tasks,
    get_task_status_counts,
    get_evidence_records,
    get_financial_coverage,
    get_financial_extraction_preview,
    get_strategic_coverage,
    get_company_coverage,
    get_cohort_intelligence_coverage,
    get_frontend_data_snapshot,
)

from frontend.components import (
    render_brand,
    render_page_header,
    render_hero,
    render_kpi,
    render_panel_header,
    render_status,
    render_empty_state,
    render_footer,
    format_number,
    format_date,
    safe_text,
    render_document_link,
)

APP_VERSION = "1.1.0"


# =========================================================
# PAGE CONFIGURATION
# =========================================================

st.set_page_config(
    page_title="Company Lens | Corporate Intelligence",
    page_icon="◈",
    layout="wide",
    initial_sidebar_state="expanded",
)

apply_custom_styles()

PAGES = [
    "Overview",
    "Company Explorer",
    "Financial Intelligence",
    "Anomaly Detection",
    "Strategic Intelligence",
    "Opportunity Radar",
    "Intelligence Scorecard",
    "Evidence Explorer",
    "AI Research",
    "Operations Centre",
]


# =========================================================
# PRESENTATION HELPERS
# =========================================================

def pretty_label(value):
    """Convert database field names into readable labels."""
    if not isinstance(value, str):
        return str(value)

    replacements = {
        "pdf": "PDF",
        "eps": "EPS",
        "pat": "PAT",
        "yoy": "Year-on-year",
        "sha256": "SHA-256",
        "ai": "AI",
        "url": "URL",
        "id": "ID",
    }

    words = value.replace("_", " ").replace("-", " ").split()
    return " ".join(
        replacements.get(word.lower(), word.capitalize())
        for word in words
    )


def industry_sector_label(industry, stored_sector=None):
    """Map source industry labels to a broad, explicitly derived sector."""
    if stored_sector and str(stored_sector).strip().lower() not in {"unknown", "none", "n/a"}:
        return str(stored_sector).strip()
    value = str(industry or "").lower()
    rules = [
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
    ]
    for terms, sector in rules:
        if any(term in value for term in terms):
            return sector
    return "Sector not classified"


def is_scalar(value):
    return value is None or isinstance(
        value, (str, int, float, bool)
    )


def display_scalar(value):
    """Format individual values without exposing Python representations."""
    if value is None:
        return "—"

    if isinstance(value, bool):
        return "Yes" if value else "No"

    if isinstance(value, float):
        return format_number(value)

    if isinstance(value, (str, int)):
        return value

    return str(value)


def display_structured_data(data, depth=0, max_depth=5):
    """
    Display nested report data as labelled sections and tables.
    Never uses st.json or raw dictionary output.
    """
    if data is None:
        st.caption("No additional information available.")
        return

    if depth >= max_depth:
        st.caption("Additional nested detail omitted at this display level.")
        return

    if isinstance(data, dict):
        if not data:
            st.caption("No data available.")
            return

        scalar_items = {
            key: value
            for key, value in data.items()
            if is_scalar(value)
        }

        nested_items = {
            key: value
            for key, value in data.items()
            if not is_scalar(value)
        }

        if scalar_items:
            rows = [
                {
                    "Field": pretty_label(key),
                    "Value": display_scalar(value),
                }
                for key, value in scalar_items.items()
            ]

            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
            )

        for key, value in nested_items.items():
            label = pretty_label(key)

            if isinstance(value, list):
                with st.expander(
                    f"{label} · {len(value)} item(s)",
                    expanded=False,
                ):
                    display_structured_data(
                        value, depth + 1, max_depth
                    )
            else:
                with st.expander(label, expanded=False):
                    display_structured_data(
                        value, depth + 1, max_depth
                    )

    elif isinstance(data, list):
        if not data:
            st.caption("No items available.")
            return

        if all(isinstance(item, dict) for item in data):
            scalar_rows = []

            for item in data:
                scalar_rows.append({
                    pretty_label(key): display_scalar(value)
                    for key, value in item.items()
                    if is_scalar(value)
                })

            if scalar_rows and any(scalar_rows):
                st.dataframe(
                    pd.DataFrame(scalar_rows),
                    use_container_width=True,
                    hide_index=True,
                )

            for index, item in enumerate(data, start=1):
                nested = {
                    key: value
                    for key, value in item.items()
                    if not is_scalar(value)
                }

                if nested:
                    title = (
                        item.get("title")
                        or item.get("name")
                        or item.get("metric")
                        or f"Item {index}"
                    )

                    with st.expander(str(title)):
                        display_structured_data(
                            nested, depth + 1, max_depth
                        )

        elif all(is_scalar(item) for item in data):
            for item in data:
                st.write(f"• {display_scalar(item)}")

        else:
            for index, item in enumerate(data, start=1):
                with st.expander(f"Item {index}"):
                    display_structured_data(
                        item, depth + 1, max_depth
                    )

    else:
        st.write(display_scalar(data))


def display_report_details(title, data):
    """Readable replacement for raw JSON report panels."""
    if not data:
        return

    with st.expander(title, expanded=False):
        display_structured_data(data)


def display_findings(findings, limit=30):
    if not isinstance(findings, list) or not findings:
        render_empty_state(
            "No findings available",
            "This report currently contains no displayable findings.",
        )
        return

    for index, item in enumerate(findings[:limit], start=1):
        if not isinstance(item, dict):
            st.write(display_scalar(item))
            continue

        title = (
            item.get("title")
            or item.get("theme")
            or item.get("category")
            or item.get("metric")
            or f"Finding {index}"
        )

        description = (
            item.get("observation")
            or item.get("description")
            or item.get("summary")
            or item.get("explanation")
            or ""
        )

        with st.expander(
            f"{index:02d} · {title}",
            expanded=index == 1,
        ):
            if description:
                st.write(description)

            remaining = {
                key: value
                for key, value in item.items()
                if key not in {
                    "title", "theme", "category", "metric",
                    "observation", "description", "summary",
                    "explanation",
                }
            }

            display_structured_data(remaining)


def display_source_references(references):
    if not isinstance(references, list) or not references:
        st.info("No source references are attached to this report.")
        return

    for index, source in enumerate(references, start=1):
        if not isinstance(source, dict):
            continue

        title = source.get("document_title") or f"Source {index}"

        with st.expander(f"{index}. {title}"):
            st.write(
                f"**Printed page:** "
                f"{source.get('printed_page_number', 'Not specified')}"
            )
            page_reference = source.get(
                "pdf_page_number", source.get("pdf_page_index", "Not specified")
            )
            st.write(f"**PDF page reference:** {page_reference}")
            if source.get("page_number_convention"):
                st.caption(source["page_number_convention"])
            st.write(
                f"**Validation:** "
                f"{source.get('validation_status') or 'Not recorded'}"
            )
            st.write(
                f"**Period:** "
                f"{source.get('period') or source.get('financial_year') or 'Not recorded'}"
            )
            render_document_link(
                source.get("source_url") or source.get("document_url")
            )


def filing_has_verified_download(filing):
    """Require successful downloader metadata and an existing local PDF."""
    local_path = filing.get("local_path")
    if (
        filing.get("document_status") != "downloaded"
        or not local_path
        or not filing.get("sha256")
    ):
        return False
    try:
        return Path(local_path).is_file()
    except (OSError, TypeError, ValueError):
        return False


def filing_download_label(filing):
    """Describe download state from verified metadata and local file presence."""
    status = filing.get("document_status")
    if status == "downloaded":
        if filing_has_verified_download(filing):
            return "Verified PDF"
        return "Downloaded · local file or metadata missing"
    if status == "download_failed":
        return "Download failed"
    try:
        from pipeline.document_downloader import is_target_filing
        return (
            "Awaiting download"
            if is_target_filing(filing)
            else "Not selected by download policy"
        )
    except Exception:
        return "Not yet downloaded" if status == "discovered" else "Not recorded"


def filing_extraction_label(filing, db=None, symbol=None):
    status = filing.get("extraction_status")
    if status == "completed" and db is not None:
        page_count = filing_page_count(db, filing, symbol)
        return "Completed" if isinstance(page_count, int) and page_count > 0 else "No persisted page records"
    if status:
        return str(status).replace("_", " ").title()
    download = filing.get("document_status")
    if download == "downloaded":
        return "Not started"
    if download == "discovered":
        return "Waiting for verified download"
    if download == "download_failed":
        return "Blocked by download failure"
    return "Not recorded"


def filing_page_count(db, filing, symbol=None):
    """Use persisted page-level records as the authoritative page count."""
    document_hash = filing.get("sha256") or filing.get("document_sha256")
    document_url = filing.get("document_url")
    query = {"company_symbol": symbol} if symbol else {}

    if document_hash:
        query["document_sha256"] = document_hash
    elif document_url:
        query["document_url"] = document_url
    else:
        return 0 if filing.get("extraction_status") == "completed" else "Not extracted"

    count = db.document_pages.count_documents(query)
    if count:
        return count
    if filing.get("extraction_status") == "completed":
        return 0
    if filing.get("extraction_status") == "needs_ocr":
        return 0
    return "Not extracted"


def display_profitability_indicators(profitability):
    """Render profitability data as four visual metric cards."""
    if not isinstance(profitability, dict) or not profitability:
        st.info("No profitability indicators are available.")
        return

    indicators = [
        (
            "net_profit_margin",
            "Net profit margin",
            "%",
        ),
        (
            "profit_before_tax_margin",
            "Profit before tax margin",
            "%",
        ),
        (
            "profit_for_the_year_margin",
            "Profit for the year margin",
            "%",
        ),
        (
            "expense_to_revenue_ratio",
            "Expense-to-revenue ratio",
            "%",
        ),
    ]

    available = [
        item for item in indicators
        if isinstance(profitability.get(item[0]), dict)
    ]

    if not available:
        display_structured_data(profitability)
        return

    cols = st.columns(2)

    for index, (key, label, unit) in enumerate(available):
        item = profitability[key]
        current = item.get("current_period")
        previous = item.get("previous_period")
        change = item.get("percentage_point_change")

        with cols[index % 2]:
            with st.container(border=True):
                st.caption(label.upper())

                if current is not None:
                    st.metric(
                        label="Current period",
                        value=f"{format_number(current)}{unit}",
                        delta=(
                            f"{change:+.2f} percentage points"
                            if isinstance(change, (int, float))
                            else None
                        ),
                        delta_color="normal",
                    )
                else:
                    st.metric("Current period", "—")

                st.caption(
                    f"Previous period: "
                    f"{display_scalar(previous)}{unit}"
                )


def get_selected_company(db):
    """Select a company by its unique symbol from the frozen 57-company cohort."""
    companies = [
        item for item in get_companies(db)
        if isinstance(item.get("symbol"), str) and item["symbol"].strip()
    ]
    companies_by_symbol = {
        item["symbol"]: item for item in companies
    }
    symbols = [item["symbol"] for item in companies]

    if not symbols:
        st.warning(
            "No registered companies from the configured 57-company cohort were found. "
            "Check the MongoDB registry and project-scope configuration."
        )
        return None

    if len(symbols) != 57:
        st.warning(
            f"Company selector loaded {len(symbols)} of the expected 57 project companies. "
            "The missing registry entries are not being silently substituted."
        )

    def company_label(symbol):
        item = companies_by_symbol[symbol]
        return f'{item.get("company_name") or symbol} ({symbol})'

    # Store the symbol, not the display label, so duplicate/renamed company
    # names cannot collapse options or invalidate the selected value.
    current = st.session_state.get("global_company_selector")
    if current not in symbols:
        current = symbols[0]

    return st.selectbox(
        "Active company",
        options=symbols,
        index=symbols.index(current),
        format_func=company_label,
        key="global_company_selector",
        help="Choose any registered member of the frozen 57-company project cohort.",
    )


# =========================================================
# OVERVIEW
# =========================================================

def render_overview(db):
    render_page_header(
        "COMMAND CENTRE",
        "Intelligence at a glance.",
        "A unified view of corporate filings, financial performance and strategic signals.",
    )

    data = get_dashboard_data(db)
    counts = data["counts"]
    coverage = data["coverage"]
    task_status = data["task_status"]

    render_hero(
        "See beyond the numbers.",
        "Discover corporate developments, examine financial signals and trace every insight back to its source.",
    )

    # Separate implementation completeness from live data coverage. A module
    # can be implemented while a company's source data is still unavailable
    # or awaiting validation; the dashboard must communicate both honestly.
    module_register = [
        {
            "Module": "Company Selector",
            "Implementation": "Implemented",
            "Operational scope": "Frozen 57-company cohort; shared active-company context.",
            "Data dependency / limitation": "Requires all 57 cohort registry entries.",
        },
        {
            "Module": "Company Explorer",
            "Implementation": "Implemented",
            "Operational scope": "Company directory, filing history and document lifecycle coverage.",
            "Data dependency / limitation": "Filing discovery, PDF download and complete page extraction are source-dependent.",
        },
        {
            "Module": "Financial Intelligence",
            "Implementation": "Implemented",
            "Operational scope": "PDF-text candidate extraction, source/evidence validation, financial trends and margins.",
            "Data dependency / limitation": "Trend analysis requires persisted, validated, non-superseded financial metrics.",
        },
        {
            "Module": "Anomaly Detection",
            "Implementation": "Implemented",
            "Operational scope": "Deterministic financial screening with source-linked findings.",
            "Data dependency / limitation": "Evidence-based findings require a generated financial performance report.",
        },
        {
            "Module": "Strategic Intelligence",
            "Implementation": "Implemented",
            "Operational scope": "Layout-aware annual-report comparison and page-linked strategic evidence.",
            "Data dependency / limitation": "At least two completely extracted annual reports are required per company.",
        },
        {
            "Module": "Opportunity Radar",
            "Implementation": "Implemented",
            "Operational scope": "Cross-company aggregation of traceable strategic evidence.",
            "Data dependency / limitation": "A theme qualifies only with source evidence from at least two companies.",
        },
        {
            "Module": "Intelligence Scorecard",
            "Implementation": "Implemented",
            "Operational scope": "Weighted financial, strategic, risk and evidence-quality components.",
            "Data dependency / limitation": "Overall score is withheld until all four components are available.",
        },
        {
            "Module": "Evidence Explorer",
            "Implementation": "Implemented",
            "Operational scope": "Company, source-document, extracted-page, financial and strategic evidence graph.",
            "Data dependency / limitation": "Graph coverage reflects persisted source archives and validated evidence.",
        },
        {
            "Module": "AI Research",
            "Implementation": "Implemented · offline evidence-first",
            "Operational scope": "Company-scoped retrieval, source-backed answers and session context.",
            "Data dependency / limitation": "Paid live-AI integration is not enabled; MongoDB write limits can prevent persistence.",
        },
    ]

    with st.container(border=True):
        render_panel_header(
            "Module implementation register",
            "All nine core modules have an implemented application workflow. Live data readiness is tracked separately and is never represented as completed merely because code exists.",
        )
        register_df = pd.DataFrame(module_register)
        st.dataframe(
            register_df,
            use_container_width=True,
            hide_index=True,
            column_config={
                "Implementation": st.column_config.TextColumn(
                    "Implementation",
                    help="Code/workflow implementation status, separate from live data coverage.",
                ),
                "Operational scope": st.column_config.TextColumn("Operational scope", width="large"),
                "Data dependency / limitation": st.column_config.TextColumn(
                    "Live data dependency / limitation",
                    width="large",
                ),
            },
        )

    cols = st.columns(4)

    kpis = [
        ("PROJECT COMPANIES", counts.get("companies", 0),
         "Final 57-company cohort", "jade"),
        ("DISCOVERED FILINGS", counts.get("filings", 0),
         "Documents indexed", "blue"),
        ("EXTRACTED PAGES", counts.get("document_pages", 0),
         "Page-level document data", "amber"),
        ("RESEARCH RECORDS", counts.get("research_queries", 0),
         "Persisted research activity", "jade"),
    ]

    for col, item in zip(cols, kpis):
        with col:
            render_kpi(*item)

    left, right = st.columns([1.35, 1])

    with left:
        with st.container(border=True):
            render_panel_header(
                "Universe coverage",
                "Registered companies compared with companies that have extracted filing data.",
            )

            registered = coverage["registered_companies"]
            discovered = coverage.get("companies_with_discovered_filings", 0)
            downloaded = coverage.get("companies_with_downloaded_filings", 0)
            processed = coverage["companies_with_extracted_filings"]
            failed = coverage.get("companies_with_failures", 0)

            percentage = (
                processed / registered * 100
                if registered else 0
            )

            coverage_cols = st.columns(4)
            coverage_cols[0].metric("Registered", registered)
            coverage_cols[1].metric("Discovered", discovered)
            coverage_cols[2].metric("Downloaded", downloaded)
            coverage_cols[3].metric("Page extracted", processed)

            st.progress(min(percentage / 100, 1.0))

            st.caption(
                f"{percentage:.1f}% page-extraction coverage · "
                f"{max(0, registered - discovered)} not yet discovered · "
                f"{failed} companies with at least one failed document"
            )

            st.write(
                "Coverage is measured from filing and extraction records, "
                "not from registry membership alone. A company is counted as "
                "extracted only when at least one filing has completed page extraction."
            )

    with right:
        with st.container(border=True):
            render_panel_header(
                "Agent task health",
                "Task states recorded in the task ledger.",
            )

            total_tasks = sum(task_status.values())
            st.metric("Total recorded tasks", total_tasks)

            for status in ["completed", "running", "pending", "failed"]:
                count = task_status.get(status, 0)
                st.write(f"**{status.title()}**")
                st.progress(count / total_tasks if total_tasks else 0)
                st.caption(f"{count} task(s)")

    with st.container(border=True):
        render_panel_header(
            "Latest activity",
            "Recent filing discovery and agent task events.",
        )

        activity = data["recent_activity"]

        if activity:
            rows = [
                {
                    "Type": item["type"],
                    "Company": item["company"],
                    "Activity": item["description"],
                    "Status": item["status"],
                    "Date": format_date(item["date"]),
                }
                for item in activity
            ]

            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("No recent activity is available.")

    st.caption(f"MongoDB-backed dashboard · Version {APP_VERSION}")


# =========================================================
# COMPANY EXPLORER
# =========================================================

def render_company_explorer(db):
    render_page_header(
        "COMPANY DIRECTORY",
        "Company Explorer",
        "Explore the final 57-company project cohort and inspect company-level filing coverage.",
    )

    search = st.text_input(
        "Search companies",
        placeholder="Search by company name, symbol or industry...",
    )

    companies = get_companies(db, search)
    st.caption(f"{len(companies)} matching companies")

    if not companies:
        render_empty_state(
            "No matching companies",
            "Try another company name, symbol or industry.",
        )
        return

    rows = []

    for company in companies:
        symbol = company.get("symbol")

        company_filings = list(
            db.filings.find({"company_symbol": symbol})
        )
        filing_count = len(company_filings)

        from pipeline.document_downloader import is_target_filing
        target_filings = [
            filing for filing in company_filings
            if is_target_filing(filing)
        ]
        verified_downloads = [
            filing for filing in target_filings
            if filing_has_verified_download(filing)
        ]
        failed_downloads = [
            filing for filing in target_filings
            if filing.get("document_status") == "download_failed"
        ]
        if not target_filings:
            download_label = "No target documents"
        elif len(verified_downloads) == len(target_filings):
            download_label = "Completed"
        elif verified_downloads:
            download_label = "Partial"
        elif failed_downloads:
            download_label = (
                "Failed"
                if len(failed_downloads) == len(target_filings)
                else "Partial"
            )
        else:
            download_label = "Pending"

        extracted_document_count = len(db.document_pages.distinct(
            "document_sha256",
            {"company_symbol": symbol},
        ))
        extracted_page_count = db.document_pages.count_documents({
            "company_symbol": symbol,
        })

        pipeline_status = company.get("nifty100_pipeline", {})

        rows.append({
            "Company": company.get("company_name"),
            "Symbol": symbol,
            "Industry": company.get("industry") or "Not supplied",
            "Sector": industry_sector_label(
                company.get("industry"), company.get("sector")
            ),
            "Registry": company.get("registry_status"),
            "Discovery": pipeline_status.get("discovery_status", "not_started"),
            "Download": download_label,
            "Verified downloads": len(verified_downloads),
            "Target downloads": len(target_filings),
            "Extraction": (
                "completed"
                if extracted_page_count > 0
                else (
                    "no persisted page records"
                    if pipeline_status.get("extraction_status") == "completed"
                    else pipeline_status.get("extraction_status", "not_started")
                )
            ),
            "Strategic": pipeline_status.get("strategic_status", "not_started"),
            "Filings": filing_count,
            "Extracted documents": extracted_document_count,
            "Extracted pages": extracted_page_count,
        })

    company_df = pd.DataFrame(rows)
    st.dataframe(
        company_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "Industry": st.column_config.TextColumn(
                "Industry", width="large",
                help="Full industry label from the source constituent registry."
            ),
            "Sector": st.column_config.TextColumn(
                "Sector", width="medium",
                help="Broad sector derived from the source industry label."
            ),
        },
    )

    symbols = [
        c.get("symbol") for c in companies if c.get("symbol")
    ]

    if symbols:
        selected = st.selectbox(
            "Open company profile",
            symbols,
            key="company_profile_selector",
        )

        company = get_company(db, selected)

        if company:
            st.markdown("---")
            st.subheader(company.get("company_name", selected))

            col1, col2, col3 = st.columns(3)
            col1.metric("Symbol", selected)
            col2.metric("Industry", company.get("industry") or "Not supplied")
            col3.metric(
                "Sector",
                industry_sector_label(company.get("industry"), company.get("sector"))
            )

            filings = get_filings(db, selected)
            st.markdown("#### Filing history")

            if filings:
                st.dataframe(
                    pd.DataFrame([
                        {
                            "Title": f.get("filing_title"),
                            "Type": f.get("filing_type"),
                            "Financial year / period": (
                                f.get("financial_year")
                                or f.get("quarter_end_date")
                                or "Not specified"
                            ),
                            "Download": filing_download_label(f),
                            "Extraction": filing_extraction_label(f, db, selected),
                            "Pages": str(filing_page_count(db, f, selected)),
                        }
                        for f in filings
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.info("No filings discovered for this company.")


# =========================================================
# FINANCIAL INTELLIGENCE
# =========================================================

def render_financial_intelligence(db, symbol):
    render_page_header(
        "FINANCIAL ANALYSIS",
        "Financial Intelligence",
        "Validated consolidated financial metrics, performance trends and profitability indicators.",
    )
    st.caption(
        f"Active company: {symbol or 'Not selected'} · "
        "Use the Active Company selector in the sidebar to switch among the 57 project companies."
    )
    if not symbol:
        st.warning("Select a company from the Active Company selector to inspect its financial intelligence.")
        return

    coverage = get_financial_coverage(db, symbol)
    records = get_validated_financial_data(db, symbol)
    report = get_financial_performance_report(db, symbol)

    st.markdown("### Financial data coverage")
    coverage_items = [
        ("Validated metrics", "validated_records"),
        ("Pending candidates", "pending_records"),
        ("Pending review", "pending_review_records"),
        ("Rejected candidates", "rejected_records"),
        ("Extracted pages", "extracted_pages"),
        ("Evidence records", "extracted_evidence"),
        ("Validated evidence", "validated_evidence"),
        ("Pending evidence", "pending_evidence"),
        ("Rejected evidence", "rejected_evidence"),
        ("Stored candidates", "total_candidates"),
    ]
    coverage_cols = st.columns(4)
    for index, (label, key) in enumerate(coverage_items):
        coverage_cols[index % 4].metric(label, coverage.get(key, 0))

    if not records:
        st.info(
            "No validated financial metrics are stored for this company yet. "
            "The counts above reflect persisted records only; extracted PDF pages are not automatically validated financial metrics."
        )
        st.warning(
            "The financial trend graph cannot be plotted until numeric metrics are extracted, "
            "reviewed and stored with validation_status='validated'. The dashboard will not "
            "substitute page counts, unvalidated parser candidates or another company's figures."
        )

    with st.expander("Run read-only financial extraction preview", expanded=not bool(records)):
        st.write(
            "Scan this company's extracted page text with the existing conservative financial parser. "
            "This preview does not write candidates or change validation statuses in MongoDB."
        )
        if st.button(
            "Run extraction preview",
            key=f"financial_extraction_preview_{symbol}",
            type="primary",
        ):
            with st.spinner(f"Scanning extracted pages for {symbol}..."):
                try:
                    st.session_state[f"financial_extraction_preview_result_{symbol}"] = (
                        get_financial_extraction_preview(db, symbol)
                    )
                    st.session_state.pop(f"financial_extraction_preview_error_{symbol}", None)
                except Exception as error:
                    st.session_state[f"financial_extraction_preview_error_{symbol}"] = (
                        f"{type(error).__name__}: {error}"
                    )

        preview_error = st.session_state.get(
            f"financial_extraction_preview_error_{symbol}"
        )
        if preview_error:
            st.error(f"Extraction preview failed: {preview_error}")

        preview = st.session_state.get(
            f"financial_extraction_preview_result_{symbol}"
        )
        if preview:
            p1, p2, p3 = st.columns(3)
            p1.metric("Pages scanned", preview.get("pages_scanned", 0))
            p2.metric("Parser candidates", preview.get("candidate_count", 0))
            p3.metric("Example rows shown", len(preview.get("examples", [])))
            st.caption(
                "Read-only preview · candidates remain unpersisted and unvalidated. "
                "A candidate is not a confirmed financial result."
            )
            outcomes = preview.get("page_outcomes", {})
            if outcomes:
                st.markdown("**Page parser outcomes**")
                st.dataframe(
                    pd.DataFrame([
                        {"Outcome": pretty_label(key), "Pages": value}
                        for key, value in sorted(outcomes.items())
                    ]),
                    use_container_width=True,
                    hide_index=True,
                )
            examples = preview.get("examples", [])
            if examples:
                st.markdown("**Candidate examples**")
                example_df = pd.DataFrame(examples)
                visible = [
                    field for field in [
                        "metric", "metric_value", "unit", "period_label",
                        "consolidation", "page_number", "source_excerpt",
                    ] if field in example_df.columns
                ]
                st.dataframe(
                    example_df[visible].rename(columns={
                        "metric": "Metric",
                        "metric_value": "Candidate value",
                        "unit": "Unit",
                        "period_label": "Period",
                        "consolidation": "Basis",
                        "page_number": "PDF page",
                        "source_excerpt": "Source excerpt",
                    }),
                    use_container_width=True,
                    hide_index=True,
                )
            elif preview.get("pages_scanned", 0):
                st.info(
                    "The parser found no unambiguous candidate rows in the scanned pages. "
                    "See page outcomes above to understand which conservative checks were not met."
                )
            else:
                st.warning(
                    "No page records with readable text and a document hash were found for this company."
                )

    if records:
        df = pd.DataFrame(records)
        if "metric" not in df.columns or "metric_value" not in df.columns:
            st.error("Financial records do not contain the expected metric fields.")
            return

        df["metric_value"] = pd.to_numeric(df["metric_value"], errors="coerce")
        df = df.dropna(subset=["metric_value"])
        if "period_label" not in df.columns:
            df["period_label"] = "Period not recorded"
        periods = sorted(df["period_label"].dropna().astype(str).unique().tolist())

        col1, col2, col3 = st.columns(3)
        consolidation_values = sorted(
            value for value in df.get("consolidation", pd.Series(dtype=str))
            .dropna().astype(str).unique().tolist()
        )
        col1.metric("Validated metric records", len(df))
        col2.metric("Reporting periods", len(periods))
        col3.metric(
            "Consolidation",
            ", ".join(consolidation_values) if consolidation_values else "Not recorded"
        )

        st.markdown("### Financial trend explorer")
        metric_labels = {
            "revenue_from_operations": "Revenue from operations",
            "profit_after_tax": "Profit after tax",
            "total_income": "Total income",
            "total_expenses": "Total expenses",
            "other_income": "Other income",
            "profit_for_the_year": "Profit for the year",
            "profit_attributable_to_owners": "Profit attributable to owners",
            "basic_eps": "Basic EPS",
        }
        available_metrics = sorted(df["metric"].dropna().unique().tolist())
        default_metrics = [
            metric for metric in [
                "revenue_from_operations", "profit_after_tax", "total_income",
            ] if metric in available_metrics
        ]
        selected_metrics = st.multiselect(
            "Select financial metrics",
            available_metrics,
            default=default_metrics,
            format_func=lambda x: metric_labels.get(x, pretty_label(x)),
        )
        chart_df = df[df["metric"].isin(selected_metrics)].copy()
        if not chart_df.empty:
            if "unit" not in chart_df.columns:
                chart_df["unit"] = "Unit not recorded"
            if "consolidation" not in chart_df.columns:
                chart_df["consolidation"] = "Basis not recorded"
            chart_df["unit"] = chart_df["unit"].fillna("Unit not recorded")
            chart_df["consolidation"] = chart_df["consolidation"].fillna("Basis not recorded")
            identity = ["metric", "period_label", "consolidation", "unit"]
            value_counts = chart_df.groupby(identity, dropna=False)["metric_value"].nunique()
            conflict_keys = set(
                key for key, count in value_counts.items() if count > 1
            )
            if conflict_keys:
                st.warning(
                    f"{len(conflict_keys)} metric-period combination(s) have conflicting "
                    "validated values across source documents. They are excluded from the trend chart "
                    "until reviewed; the source records remain visible below."
                )
                conflict_mask = chart_df.apply(
                    lambda row: (
                        row["metric"], row["period_label"],
                        row["consolidation"], row["unit"]
                    ) in conflict_keys,
                    axis=1,
                )
                chart_df = chart_df.loc[~conflict_mask].copy()
            chart_df = chart_df.drop_duplicates(
                subset=identity + ["metric_value"], keep="first",
            )
            for (unit, basis), unit_df in chart_df.groupby(
                ["unit", "consolidation"], dropna=False
            ):
                unit_label = "Unit not recorded" if pd.isna(unit) or not unit else str(unit)
                basis_label = "Basis not recorded" if pd.isna(basis) or not basis else str(basis)
                st.markdown(f"#### Trend · {unit_label} · {basis_label}")
                chart_data = unit_df.pivot_table(
                    index="period_label", columns="metric",
                    values="metric_value", aggfunc="first",
                ).sort_index()
                chart_data.columns = [
                    metric_labels.get(metric, pretty_label(metric))
                    for metric in chart_data.columns
                ]
                if not chart_data.empty:
                    st.line_chart(chart_data, use_container_width=True)
            if chart_df.empty:
                st.info("No unambiguous metric-period values remain for plotting.")
        else:
            st.info("Select one or more metrics to display the trend.")

        st.markdown("### Validated financial records")
        display_df = df.copy()
        display_df["metric"] = display_df["metric"].map(
            lambda x: metric_labels.get(x, pretty_label(x))
        )
        columns = [
            "metric", "period_label", "metric_value", "unit", "consolidation",
            "document_sha256", "document_url", "page_number",
            "page_number_convention", "printed_page_number", "validation_status",
        ]
        available_columns = [column for column in columns if column in display_df.columns]
        st.dataframe(
            display_df[available_columns].rename(columns={
                "metric": "Metric", "period_label": "Period",
                "metric_value": "Value", "unit": "Unit",
                "consolidation": "Basis", "document_sha256": "Document SHA-256",
                "document_url": "Source URL", "page_number": "PDF page reference",
                "page_number_convention": "Page convention",
                "printed_page_number": "Printed page",
                "validation_status": "Validation",
            }),
            use_container_width=True,
            hide_index=True,
        )

    if not report:
        st.info("No financial performance report is available for this company yet.")
        return

    st.markdown("### Performance analysis")
    growth = report.get("growth_analysis", {})
    profitability = report.get("profitability_analysis", {})
    if isinstance(growth, dict) and growth:
        st.markdown("#### Year-on-year growth")
        display_structured_data(growth)
    if isinstance(profitability, dict) and profitability:
        st.markdown("#### Profitability indicators")
        display_profitability_indicators(profitability)
    st.markdown("#### Business insights")
    display_findings(report.get("business_insights", []))
    st.markdown("#### Source references")
    display_source_references(report.get("source_references", []))
    display_report_details("Additional performance report details", report)


# =========================================================
# ANOMALY DETECTION
# =========================================================

def render_anomaly_detection(db, symbol):
    render_page_header(
        "RISK & SIGNAL MONITOR",
        "Financial Anomaly Detection",
        "Review unusual movements and positive divergences identified by deterministic financial rules.",
    )
    st.caption(
        f"Active company: {symbol or 'Not selected'} · "
        "Change the selection using the Active Company control in the sidebar."
    )

    if not symbol:
        st.warning("Select a company from the Active Company selector to run anomaly screening.")
        return

    coverage = get_financial_coverage(db, symbol)
    st.metric("Validated financial inputs", coverage.get("validated_records", 0))
    if coverage.get("validated_records", 0) == 0:
        st.info(
            "Anomaly screening requires validated financial metrics. "
            "This company currently has no stored validated inputs, so the detector cannot produce evidence-based anomaly findings yet. "
            "Use Financial Intelligence to run the read-only extraction preview first."
        )

    preview_key = f"anomaly_preview_result_{symbol}"
    if st.button(
        "Run read-only anomaly screening",
        key=f"run_anomaly_preview_{symbol}",
        type="primary",
        help="Rebuild the deterministic anomaly report from currently validated financial data without writing to MongoDB.",
    ):
        with st.spinner(f"Running anomaly screening for {symbol}..."):
            try:
                performance = get_financial_performance_report(db, symbol)
                from intelligence.generalized_financial_anomaly_detector import build_anomaly_report
                st.session_state[preview_key] = build_anomaly_report(performance)
                st.session_state.pop(f"anomaly_preview_error_{symbol}", None)
            except Exception as error:
                st.session_state[f"anomaly_preview_error_{symbol}"] = (
                    f"{type(error).__name__}: {error}"
                )

    if st.session_state.get(f"anomaly_preview_error_{symbol}"):
        st.error(st.session_state[f"anomaly_preview_error_{symbol}"])

    report = st.session_state.get(preview_key)
    if report is None:
        report = get_anomaly_report(db, symbol)

    if not report:
        render_empty_state(
            "No anomaly report available",
            "Run the read-only anomaly preview after validated financial inputs are available.",
        )
        return

    summary = report.get("summary", {})
    findings = report.get("findings", [])

    if isinstance(summary, dict):
        cols = st.columns(4)

        fields = [
            ("Total findings", ("total_findings",)),
            ("High severity", ("high", "high_severity")),
            ("Watchlist", ("watchlist",)),
            ("Positive divergences", ("positive_divergences",)),
        ]

        for col, (label, keys) in zip(cols, fields):
            with col:
                value = next((summary.get(key) for key in keys if summary.get(key) is not None), 0)
                render_kpi(
                    label,
                    value,
                    "Latest available anomaly analysis",
                    "amber" if "watchlist" in keys else "jade",
                )

    st.markdown("### Detected signals")
    display_findings(findings)

    if report.get("limitations"):
        st.markdown("### Methodology limitations")
        for limitation in report["limitations"]:
            st.write(f"• {limitation}")

    display_report_details("Additional anomaly report details", report)


# =========================================================
# STRATEGIC INTELLIGENCE
# =========================================================

def render_strategic_intelligence(db, symbol):
    render_page_header(
        "CORPORATE STRATEGY",
        "Strategic Intelligence",
        "Track changes in corporate priorities, expansion, innovation, partnerships and sustainability.",
    )
    st.caption(
        f"Active company: {symbol or 'Not selected'} · "
        "Change the selection using the Active Company control in the sidebar."
    )

    preview_key = f"strategic_preview_report_{symbol}"
    preview_error_key = f"strategic_preview_error_{symbol}"

    if symbol and st.button(
        "Run read-only strategic analysis preview",
        key=f"run_strategic_preview_{symbol}",
        type="primary",
        help="Analyze this company's locally available, hash-verified annual-report PDFs without writing reports to MongoDB.",
    ):
        with st.spinner(f"Analyzing annual reports for {symbol}..."):
            try:
                from intelligence.strategic_change_tracker import run_strategic_change_tracker

                preview_result = run_strategic_change_tracker(
                    company_symbol=symbol,
                    db=db,
                    persist=False,
                )
                company_results = preview_result.get("company_results", [])
                company_result = next(
                    (
                        item for item in company_results
                        if item.get("company_symbol") == symbol
                    ),
                    {},
                )
                preview_reports = company_result.get("reports", [])
                if preview_reports:
                    st.session_state[preview_key] = preview_reports[-1]
                    st.session_state.pop(preview_error_key, None)
                else:
                    st.session_state.pop(preview_key, None)
                    st.session_state[preview_error_key] = (
                        company_result.get("reason")
                        or "No comparable annual-report pair was available."
                    )
            except Exception as error:
                st.session_state.pop(preview_key, None)
                st.session_state[preview_error_key] = (
                    f"{type(error).__name__}: {error}"
                )

    preview_error = st.session_state.get(preview_error_key)
    if preview_error:
        st.warning(f"Strategic preview could not produce a report: {preview_error}")

    report = (
        st.session_state.get(preview_key)
        or get_strategic_report(db, symbol)
    )

    if not report:
        coverage = get_strategic_coverage(db, symbol) if symbol else {}
        st.info(
            "No completed Strategic Change Tracker report is stored for this company. "
            "Use the read-only preview above to test the available annual-report pair. "
            "No strategic findings are fabricated from registry or filing metadata."
        )
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Companies in project cohort", coverage.get("cohort_companies", 57))
        c2.metric("Extracted annual reports", coverage.get("company_annual_reports_extracted", 0))
        c3.metric("Company strategic reports", coverage.get("company_strategic_reports", 0))
        c4.metric("Cohort strategic reports", coverage.get("cohort_strategic_reports", 0))
        st.caption(
            "Strategic analysis requires comparable annual-report source documents. "
            "This module will display evidence-backed findings when the tracker has completed successfully."
        )
        return

    st.markdown(
        f"**Analysis version:** {report.get('analysis_version', '—')} "
        f"· **Status:** {report.get('report_status', '—')}"
    )

    summary = report.get("summary")

    if isinstance(summary, dict):
        st.markdown("### Strategic summary")
        display_structured_data(summary)
    elif summary:
        st.write(summary)

    st.markdown("### Strategic findings")
    display_findings(report.get("findings", []))

    if report.get("limitations"):
        st.markdown("### Known limitations")
        for limitation in report["limitations"]:
            st.write(f"• {limitation}")

    if report.get("document_references"):
        st.markdown("### Source documents")
        display_source_references(report["document_references"])

    display_report_details("Additional strategic analysis details", report)


# =========================================================
# OPPORTUNITY RADAR
# =========================================================


def render_opportunity_radar(db, symbol=None):
    render_page_header(
        "CROSS-COMPANY INTELLIGENCE",
        "Opportunity Radar",
        (
            f"Explore strategic themes connected to {symbol}, with peer evidence retained for comparison."
            if symbol else
            "Identify recurring strategic themes and potential opportunities across the company universe."
        ),
    )

    report = get_opportunity_report(db)

    if not report:
        render_empty_state(
            "No opportunity report available",
            "Generate the opportunity radar report to populate this workspace.",
        )
        return

    coverage = report.get("coverage", {})
    summary = report.get("summary", {})
    all_opportunities = report.get("opportunities", [])
    opportunities = all_opportunities

    if symbol:
        focused_opportunities = []
        for item in all_opportunities:
            participating_symbols = item.get("companies", [])
            if symbol not in participating_symbols:
                continue
            company_evidence = [
                evidence for evidence in item.get("evidence", [])
                if evidence.get("company_symbol") == symbol
            ]
            focused_opportunities.append({
                **item,
                "selected_company": symbol,
                "selected_company_evidence_count": len(company_evidence),
                "peer_companies": [
                    peer for peer in participating_symbols if peer != symbol
                ],
                "evidence": company_evidence,
            })
        opportunities = focused_opportunities
        summary = {
            "selected_company": symbol,
            "relevant_themes": len(opportunities),
            "selected_company_evidence_records": sum(
                item.get("selected_company_evidence_count", 0)
                for item in opportunities
            ),
            "themes_with_peer_evidence": sum(
                1 for item in opportunities if item.get("peer_companies")
            ),
        }
        st.caption(
            f"Company focus: {symbol}. Themes are shown only when the selected company "
            "has source evidence; peer breadth is retained for comparison."
        )

    if not isinstance(coverage, dict):
        coverage = {}

    if not isinstance(summary, dict):
        summary = {}

    # Participating companies may be stored as a list
    # rather than as a numeric count.
    participating = coverage.get("participating_companies", [])

    if isinstance(participating, list):
        participating_count = len(participating)
        participating_symbols = participating
    elif isinstance(participating, (int, float)):
        participating_count = int(participating)
        participating_symbols = []
    else:
        participating_count = 0
        participating_symbols = []

    registered = coverage.get(
        "registered_companies",
        coverage.get("registered_company_count", 0),
    )

    if not isinstance(registered, (int, float)):
        registered = 0

    st.markdown("### Cohort-wide coverage overview")

    col1, col2, col3 = st.columns(3)

    col1.metric(
        "Registered companies",
        int(registered),
    )

    col2.metric(
        "Participating companies",
        participating_count,
    )

    st.caption(
        "Coverage status: "
        + str(report.get("overall_status", "Not recorded")).replace("_", " ").title()
    )

    # Display actual peer participants while retaining the cohort denominator.
    if symbol:
        participating_symbols = [
            peer for peer in participating_symbols if peer != symbol
        ]
    if participating_symbols:
        st.markdown(
            "#### Peer companies contributing evidence"
            if symbol else "#### Participating companies"
        )
        st.write(", ".join(str(peer) for peer in participating_symbols))

    elif participating_count == 0:
        st.info(
            "No companies currently have sufficient evidence "
            "to participate in the opportunity analysis."
        )

    if registered:
        coverage_percentage = (
            participating_count / registered
        ) * 100

        st.progress(
            min(coverage_percentage / 100, 1.0)
        )

        st.caption(
            f"{coverage_percentage:.1f}% participation coverage"
        )

    st.markdown("---")
    st.markdown("### Opportunity summary")

    if summary:
        display_structured_data(summary)
    else:
        st.info("No opportunity summary is available.")

    st.markdown("### Identified themes")

    if symbol and not opportunities:
        st.info(
            f"No cross-company opportunity themes currently contain source evidence "
            f"for {symbol}. The cohort-wide radar remains available as peer context."
        )
    else:
        display_findings(opportunities)

    if report.get("limitations"):
        st.markdown("### Coverage limitations")

        for limitation in report["limitations"]:
            st.write(f"• {limitation}")

    report_details = {
        key: value for key, value in report.items()
        if key != "opportunities"
    }
    if symbol:
        report_details["selected_company_themes"] = opportunities
    display_report_details(
        "Additional opportunity radar details",
        report_details,
    )


# =========================================================
# INTELLIGENCE SCORECARD
# =========================================================

def render_scorecard(db, symbol=None):
    render_page_header(
        "COMPANY QUALITY FRAMEWORK",
        "Company Intelligence Scorecard",
        "A structured view of financial performance, strategic signals, risk indicators and evidence quality.",
    )

    report = get_scorecard_report(db)

    if not report:
        render_empty_state(
            "No scorecard report available",
            "Generate the company intelligence scorecard to populate this section.",
        )
        return

    summary = report.get("summary", {})
    all_scorecards = report.get("scorecards", [])
    scorecards = all_scorecards
    if symbol:
        scorecards = [
            item for item in all_scorecards
            if item.get("company_symbol") == symbol
        ]
        st.caption(
            f"Company focus: {symbol}. The selected company's scorecard is shown first; "
            "cohort-wide comparisons remain available below."
        )

    if isinstance(summary, dict) and summary:
        st.markdown("### Cohort coverage summary")
        display_structured_data(summary)

    if isinstance(scorecards, list) and scorecards:
        rows = []

        for item in scorecards:
            if isinstance(item, dict):
                rows.append({
                    pretty_label(key): value
                    for key, value in item.items()
                    if is_scalar(value)
                })

        if rows:
            st.markdown("### Company scorecards")
            st.dataframe(
                pd.DataFrame(rows),
                use_container_width=True,
                hide_index=True,
            )

        for item in scorecards:
            if isinstance(item, dict):
                company_label = item.get("company_symbol", "Company")
                with st.expander(f"Scorecard details — {company_label}"):
                    display_structured_data(item)

    if symbol:
        if not scorecards:
            st.info(
                f"No scorecard record is available for {symbol}. "
                "The scorecard will remain partial until its underlying financial, "
                "strategic, risk and evidence inputs are available."
            )
        with st.expander("Cohort-wide scorecards · all 57 companies"):
            cohort_rows = [
                {
                    pretty_label(key): value
                    for key, value in item.items()
                    if is_scalar(value)
                }
                for item in all_scorecards
                if isinstance(item, dict)
            ]
            if cohort_rows:
                st.dataframe(
                    pd.DataFrame(cohort_rows),
                    use_container_width=True,
                    hide_index=True,
                )

    if report.get("limitations"):
        st.markdown("### Scoring limitations")
        for limitation in report["limitations"]:
            st.write(f"• {limitation}")

    st.caption(
        "Scores are prototype intelligence indicators, not investment advice, "
        "credit ratings or audited opinions."
    )

    report_details = {
        key: value for key, value in report.items()
        if key != "scorecards"
    }
    display_report_details("Additional scorecard report details", report_details)


# =========================================================
# EVIDENCE EXPLORER
# =========================================================

def render_evidence_explorer(db, symbol):
    render_page_header(
        "SOURCE TRACEABILITY",
        "Evidence Explorer",
        "Inspect validated evidence, original source excerpts and document page references.",
    )
    st.caption(
        f"Active company: {symbol or 'Not selected'} · "
        "Change the selection using the Active Company control in the sidebar."
    )

    records = get_evidence_records(db, symbol, limit=250)
    graph = get_evidence_graph_report(db)

    if graph:
        graph_nodes = graph.get("nodes", [])
        graph_edges = graph.get("edges", [])
        if symbol:
            graph_nodes = [
                node for node in graph_nodes
                if node.get("company_symbol") == symbol
            ]
            selected_node_ids = {
                node.get("node_id") for node in graph_nodes
                if node.get("node_id")
            }
            graph_edges = [
                edge for edge in graph_edges
                if edge.get("source") in selected_node_ids
                and edge.get("target") in selected_node_ids
            ]

        node_counts = {}
        for node in graph_nodes:
            node_type = node.get("node_type", "unknown")
            node_counts[node_type] = node_counts.get(node_type, 0) + 1

        relationship_counts = {}
        for edge in graph_edges:
            relationship = edge.get("relationship", "unknown")
            relationship_counts[relationship] = (
                relationship_counts.get(relationship, 0) + 1
            )

        graph_summary = {
            "total_nodes": len(graph_nodes),
            "total_edges": len(graph_edges),
        }

        st.markdown("### Evidence graph")
        if symbol:
            st.caption(f"Graph subnetwork for {symbol}; no other company's nodes are included.")

        col1, col2, col3 = st.columns(3)
        col1.metric("Graph nodes", graph_summary["total_nodes"])
        col2.metric("Graph edges", graph_summary["total_edges"])
        col3.metric("Evidence records", len(records))

        if node_counts:
            st.markdown("#### Node types")
            st.dataframe(
                pd.DataFrame([
                    {"Node type": pretty_label(k), "Count": v}
                    for k, v in node_counts.items()
                ]),
                use_container_width=True,
                hide_index=True,
            )

        if relationship_counts:
            st.markdown("#### Relationship types")
            st.dataframe(
                pd.DataFrame([
                    {"Relationship": pretty_label(k), "Count": v}
                    for k, v in relationship_counts.items()
                ]),
                use_container_width=True,
                hide_index=True,
            )

        graph_view = {
            **graph,
            "nodes": graph_nodes,
            "edges": graph_edges,
            "summary": graph_summary,
            "node_type_counts": node_counts,
            "relationship_counts": relationship_counts,
        }
        display_report_details("Additional graph report details", graph_view)

    st.markdown("### Validated source evidence")

    if not records:
        render_empty_state(
            "No validated evidence records",
            "Evidence will appear when validated extraction records are available.",
        )
        return

    for index, record in enumerate(records, start=1):
        metric = pretty_label(record.get("metric", "Evidence"))
        period = record.get("period_label", "Unknown period")

        with st.expander(f"{index:02d} · {metric} · {period}"):
            st.write(
                f"**Value:** {record.get('metric_value')} "
                f"{record.get('unit', '')}"
            )
            st.write(
                f"**PDF page reference:** {record.get('page_number', '—')}"
            )
            st.write(
                f"**Printed page:** "
                f"{record.get('printed_page_number') or 'Not recorded'}"
            )
            if record.get("page_number_convention"):
                st.caption(record["page_number_convention"])
            st.write(
                f"**Consolidation:** "
                f"{record.get('consolidation', '—')}"
            )
            st.write(
                f"**Document hash:** "
                f"{record.get('document_sha256', '—')}"
            )

            st.markdown("**Source excerpt**")
            excerpt = record.get(
                "source_excerpt", "No excerpt stored."
            )
            st.text(excerpt)

            render_document_link(record.get("source_url"))


# =========================================================
# AI RESEARCH
# =========================================================

def render_ai_research(db, symbol=None):
    render_page_header(
        "RESEARCH WORKSPACE",
        "AI Research",
        "Ask company-specific questions and review evidence-first research history and follow-up sessions.",
    )

    st.info(
        "Research uses the existing evidence-first engine and offline mock AI orchestration. "
        "Paid live-API-generated answers are not enabled; factual responses are grounded in "
        "stored financial, strategic and anomaly evidence."
    )
    if symbol:
        st.caption(f"Active company filter: {symbol}")
        company = get_company(db, symbol) or {}
        company_name = company.get("company_name") or symbol
        with st.container(border=True):
            st.markdown("### Ask a company research question")
            question = st.text_area(
                "Research question",
                placeholder=(
                    f"Example: What are the key revenue, profitability and strategic "
                    f"developments for {company_name}?"
                ),
                key=f"ai_research_question_{symbol}",
                height=100,
            )
            if st.button(
                f"Research {symbol}",
                key=f"run_ai_research_{symbol}",
                type="primary",
            ):
                if not question.strip():
                    st.warning("Enter a research question before starting.")
                else:
                    scoped_question = (
                        f"{company_name} ({symbol}): {question.strip()}"
                    )
                    try:
                        from intelligence.ai_research_engine import run_research
                        session_key = f"ai_research_session_{symbol}"
                        session_id = st.session_state.get(session_key)
                        session_creation_error = None
                        if not session_id:
                            try:
                                from intelligence.session_followup_memory import create_session
                                session_id = create_session(
                                    company_symbol=symbol,
                                    company_name=company_name,
                                    session_title=f"{company_name} research",
                                )
                                st.session_state[session_key] = session_id
                            except Exception as session_error:
                                # Research remains available without persistent
                                # follow-up memory when MongoDB writes are blocked.
                                session_creation_error = (
                                    f"{type(session_error).__name__}: {session_error}"
                                )

                        with st.spinner(f"Researching {company_name}..."):
                            result = run_research(
                                scoped_question,
                                session_id=session_id,
                            )
                        if isinstance(result, dict):
                            if session_creation_error:
                                result["session_memory_error"] = session_creation_error
                            st.session_state[f"latest_ai_research_result_{symbol}"] = result
                            if result.get("persistence_status") == "saved":
                                st.success("Research generated and saved.")
                            else:
                                st.warning(
                                    "Research was generated, but MongoDB did not save it. "
                                    "The answer is retained in this Streamlit session."
                                )
                        else:
                            st.warning("The research engine did not return a result.")
                    except Exception as error:
                        st.error(
                            "Research could not be saved or completed: "
                            f"{type(error).__name__}: {error}"
                        )

    if symbol:
        latest_result = st.session_state.get(
            f"latest_ai_research_result_{symbol}"
        )
        if isinstance(latest_result, dict):
            with st.container(border=True):
                st.markdown("### Latest research result · this session")
                if latest_result.get("persistence_status") == "saved":
                    st.caption("Saved to MongoDB")
                else:
                    st.caption("Session-only result · not saved to MongoDB")
                if latest_result.get("persistence_error"):
                    st.warning(latest_result["persistence_error"])
                if latest_result.get("session_memory_error"):
                    st.caption(
                        "Follow-up session memory is unavailable; the current answer is still shown. "
                        + str(latest_result["session_memory_error"])
                    )
                elif latest_result.get("session_id"):
                    st.caption("Persistent follow-up session: " + str(latest_result["session_id"]))
                st.markdown("**Answer**")
                st.write(latest_result.get("answer", "No answer returned."))
                latest_evidence = latest_result.get("evidence", [])
                st.caption(f"Evidence references: {len(latest_evidence)}")
                if latest_evidence:
                    with st.expander("View latest research evidence"):
                        for item in latest_evidence[:10]:
                            display_structured_data(item)

    records = get_research_records(db, symbol=symbol, limit=50)
    sessions = get_research_sessions(db, symbol=symbol, limit=50)

    col1, col2 = st.columns(2)
    col1.metric("Research records", len(records))
    col2.metric("Research sessions", len(sessions))

    st.markdown("### Previous research")

    if records:
        for index, record in enumerate(records, start=1):
            question = record.get("question", "Research query")

            with st.expander(f"{index:02d} · {question}"):
                st.write(
                    f"**Company:** {record.get('company_symbol', '—')}"
                )
                st.write(f"**Status:** {record.get('status', '—')}")
                st.write(
                    f"**Research version:** "
                    f"{record.get('research_version', '—')}"
                )
                st.write(
                    f"**Evidence count:** "
                    f"{record.get('evidence_count', '—')}"
                )
                quality = record.get("quality_evaluation")
                quality_preview = False
                if not isinstance(quality, dict):
                    try:
                        from intelligence.research_quality_evaluator import evaluate_research_record
                        quality = evaluate_research_record(record)
                        quality_preview = True
                    except Exception as error:
                        st.caption(
                            "Research quality preview unavailable: "
                            f"{type(error).__name__}"
                        )

                if isinstance(quality, dict):
                    st.markdown("**Research quality evaluation**")
                    st.caption(
                        "Read-only preview · not saved to MongoDB"
                        if quality_preview else "Persisted evaluation"
                    )
                    qcol1, qcol2, qcol3 = st.columns(3)
                    qcol1.metric("Evidence quality score", display_scalar(quality.get("quality_score")))
                    qcol2.metric("Quality status", pretty_label(quality.get("quality_status", "not recorded")))
                    qcol3.metric("Issues identified", quality.get("issue_count", len(quality.get("issues", []))))
                    with st.expander("Quality dimensions and critical flags"):
                        display_structured_data({
                            "dimensions": quality.get("dimensions", {}),
                            "critical_flags": quality.get("critical_flags", []),
                            "limitations": quality.get("limitations", []),
                        })
                st.write(
                    f"**Created:** {format_date(record.get('created_at'))}"
                )

                st.markdown("**Answer**")
                st.write(record.get("answer", "No answer stored."))

                evidence = record.get("evidence", [])

                if evidence:
                    st.markdown(
                        f"**Evidence references · {len(evidence)} item(s)**"
                    )

                    for evidence_index, item in enumerate(
                        evidence[:5], start=1
                    ):
                        with st.expander(
                            f"Evidence reference {evidence_index}"
                        ):
                            display_structured_data(item)

    else:
        render_empty_state(
            "No research history",
            "Research queries will appear here after they are saved.",
        )

    st.markdown("### Persistent sessions")

    if sessions:
        for session in sessions:
            with st.expander(
                session.get(
                    "session_title",
                    session.get("session_id", "Session"),
                )
            ):
                st.write(
                    f"**Company:** {session.get('company_symbol', '—')}"
                )
                st.write(f"**Status:** {session.get('status', '—')}")
                st.write(f"**Turns:** {session.get('turn_count', 0)}")
                topics = session.get("topics", [])
                if not isinstance(topics, list):
                    topics = [str(topics)] if topics else []
                st.write(f"**Topics:** {', '.join(map(str, topics))}")
                st.write(
                    f"**Updated:** {format_date(session.get('updated_at'))}"
                )
    else:
        st.info("No research sessions are stored.")


# =========================================================
# OPERATIONS CENTRE
# =========================================================

def render_operations(db, symbol=None):
    render_page_header(
        "SYSTEM OPERATIONS",
        "Operations Centre",
        (
            f"Monitor {symbol} document processing, agent execution and pipeline activity."
            if symbol else
            "Monitor document processing, agent execution and pipeline activity."
        ),
    )
    if symbol:
        st.caption(
            f"Active company: {symbol}. Task metrics, task ledger and filing records "
            "are filtered to this company; cohort coverage remains available for comparison."
        )

    task_status = get_task_status_counts(db, symbol=symbol)
    tasks = get_agent_tasks(db, symbol=symbol, limit=100)

    cols = st.columns(4)

    for col, status, accent in zip(
        cols,
        ["completed", "running", "pending", "failed"],
        ["jade", "blue", "amber", "red"],
    ):
        with col:
            render_kpi(
                status.upper(),
                task_status.get(status, 0),
                "Recorded task count",
                accent,
            )

    st.markdown("### Task ledger")

    if tasks:
        rows = []

        for task in tasks:
            rows.append({
                "Task ID": task.get("task_id"),
                "Task type": pretty_label(task.get("task_type", "")),
                "Company": task.get("company_symbol"),
                "Status": task.get("status"),
                "Attempts": task.get("attempt_count"),
                "Module": task.get("source_module"),
                "Created": format_date(task.get("created_at")),
            })

        st.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No agent tasks have been recorded.")

    st.markdown("### 57-company processing coverage")

    companies = get_companies(db)
    coverage = get_company_coverage(db)
    extracted_symbols = set(coverage.get("processed_symbols", []))
    discovered_symbols = set(coverage.get("discovered_symbols", []))
    failed_symbols = set(coverage.get("failed_symbols", []))
    intelligence_coverage = get_cohort_intelligence_coverage(db)
    company_rows = []
    for company in companies:
        company_symbol = company.get("symbol")
        pipeline = company.get("nifty100_pipeline", {})
        company_rows.append({
            "Company": company.get("company_name"),
            "Symbol": company_symbol,
            "Discovery": pipeline.get("discovery_status", "not_started"),
            "Discovered filings": "Yes" if company_symbol in discovered_symbols else "No",
            "Page extraction": "Completed" if company_symbol in extracted_symbols else "Not completed",
            "Failures": "Yes" if company_symbol in failed_symbols else "No",
            "Validated financial metrics": intelligence_coverage.get(company_symbol, {}).get("validated_financial_records", 0),
            "Performance reports": intelligence_coverage.get(company_symbol, {}).get("financial_performance_reports", 0),
            "Anomaly reports": intelligence_coverage.get(company_symbol, {}).get("anomaly_reports", 0),
            "Strategic reports": intelligence_coverage.get(company_symbol, {}).get("strategic_reports", 0),
        })
    st.caption(
        f"{len(companies)} registered cohort companies · "
        f"{len(discovered_symbols)} with discovered filings · "
        f"{len(extracted_symbols)} with extracted filings"
    )
    if symbol:
        selected_rows = [
            row for row in company_rows if row.get("Symbol") == symbol
        ]
        st.markdown(f"#### Selected company · {symbol}")
        if selected_rows:
            st.dataframe(
                pd.DataFrame(selected_rows),
                use_container_width=True,
                hide_index=True,
            )
        else:
            st.info("The selected company is not present in the current cohort registry.")
        with st.expander("All 57 company processing coverage"):
            if company_rows:
                st.dataframe(
                    pd.DataFrame(company_rows),
                    use_container_width=True,
                    hide_index=True,
                )
    elif company_rows:
        st.dataframe(
            pd.DataFrame(company_rows),
            use_container_width=True,
            hide_index=True,
        )

    st.markdown("### Document pipeline")

    filings = get_filings(db, symbol=symbol, limit=100)

    if filings:
        rows = []

        for filing in filings:
            rows.append({
                "Company": filing.get("company_symbol"),
                "Document": filing.get("filing_title"),
                "Type": pretty_label(filing.get("filing_type", "")),
                "Download": filing_download_label(filing),
                "Extraction": filing_extraction_label(
                    filing, db, filing.get("company_symbol")
                ),
                "Pages": str(filing_page_count(db, filing, filing.get("company_symbol"))),
                "Latest check": filing.get(
                    "last_download_check_status", "—"
                ),
            })

        st.dataframe(
            pd.DataFrame(rows),
            use_container_width=True,
            hide_index=True,
        )
    else:
        st.info("No filing records are available.")


# =========================================================
# MAIN APPLICATION
# =========================================================



def _frontend_table(records, title, empty_message, omit_fields=None):
    """Render bounded MongoDB records without exposing nested Python objects."""
    st.markdown(f"#### {title}")
    if not records:
        st.info(empty_message)
        return

    omit_fields = set(omit_fields or [])
    rows = []
    for record in records:
        row = {}
        for key, value in record.items():
            if key in omit_fields:
                continue
            if isinstance(value, dict):
                value = str(value)
            elif isinstance(value, list):
                value = ", ".join(str(item) for item in value[:8])
            elif key.endswith("_at"):
                value = format_date(value)
            if isinstance(value, str) and len(value) > 260:
                value = value[:257] + "..."
            row[pretty_label(key)] = value
        rows.append(row)

    st.caption(f"{len(records)} record(s) in this preview")
    table_df = pd.DataFrame(rows)
    # MongoDB fields can mix numeric values and status text. Normalize
    # object columns so Streamlit's Arrow serializer can render every row.
    for column in table_df.columns:
        if table_df[column].dtype == object:
            table_df[column] = table_df[column].map(
                lambda value: "" if value is None else str(value)
            )
    st.dataframe(
        table_df,
        use_container_width=True,
        hide_index=True,
    )


def render_live_data_workspace(db, symbol=None):
    """Expose the actual records behind modules, even when reports are absent."""
    snapshot = get_frontend_data_snapshot(db, symbol=symbol)
    counts = snapshot["counts"]
    scope_label = symbol or "All 57 cohort companies"

    st.markdown("---")
    render_page_header(
        "LIVE SOURCE DATA",
        "Module data workspace",
        f"Read-only records available for {scope_label}. Pending and rejected records are labelled, not treated as validated results.",
    )

    metric_items = [
        ("Filing records", "filings"),
        ("Financial candidates", "financial_records"),
        ("Extracted pages", "document_pages"),
        ("Evidence records", "evidence_records"),
        ("Intelligence reports", "intelligence_reports"),
        ("Agent tasks", "agent_tasks"),
    ]
    cols = st.columns(3)
    for index, (label, key) in enumerate(metric_items):
        cols[index % 3].metric(label, counts.get(key, 0))

    st.caption(
        f"Showing bounded previews from the {snapshot['cohort_size']}-company frozen cohort. "
        "Counts are database totals; tables show a limited sample to keep the dashboard responsive."
    )

    tabs = st.tabs([
        "Filings & downloads",
        "Financial records",
        "Extracted pages",
        "Evidence",
        "Reports",
        "Agent tasks",
    ])

    with tabs[0]:
        _frontend_table(
            snapshot["filings"],
            "Discovered filing and download records",
            "No filing records are stored for this selection.",
        )

    with tabs[1]:
        _frontend_table(
            snapshot["financial_records"],
            "Financial candidates and validation status",
            "No financial candidate records are stored for this selection.",
        )
        st.caption(
            "Only records marked validated are used as confirmed financial results. "
            "Pending and rejected records are shown here for traceability."
        )

    with tabs[2]:
        pages = snapshot["document_pages"]
        _frontend_table(
            pages,
            "Extracted document pages",
            "No extracted document pages are stored for this selection.",
            omit_fields={"page_text"},
        )
        for page in pages[:12]:
            text_value = page.get("page_text") or ""
            if text_value:
                label = (
                    f"{page.get('company_symbol', 'Company')} · "
                    f"PDF page {page.get('page_number', '—')} · "
                    f"{str(page.get('document_sha256', ''))[:12]}"
                )
                with st.expander(label):
                    st.text(str(text_value)[:1800])

    with tabs[3]:
        _frontend_table(
            snapshot["evidence_records"],
            "Extracted evidence and validation status",
            "No extracted evidence records are stored for this selection.",
        )

    with tabs[4]:
        _frontend_table(
            snapshot["intelligence_reports"],
            "Persisted intelligence reports",
            "No persisted intelligence reports are available yet. The other tabs show the underlying source data.",
        )

    with tabs[5]:
        _frontend_table(
            snapshot["agent_tasks"],
            "Agent task ledger",
            "No agent tasks are stored for this selection.",
        )

def main():
    client = None

    try:
        # Connect before building the sidebar so the company selector can be
        # placed at the top, where it is visible without scrolling past nav.
        client, db = get_database_connection()

        with st.sidebar:
            render_brand()
            st.markdown(
                '<div class="cl-eyebrow">ACTIVE COMPANY</div>',
                unsafe_allow_html=True,
            )
            symbol = get_selected_company(db)
            st.caption(
                "This selection scopes all company-level intelligence modules."
            )

            st.markdown("---")
            st.markdown(
                '<div class="cl-eyebrow">WORKSPACE</div>',
                unsafe_allow_html=True,
            )
            selected_page = st.radio(
                "Navigation",
                PAGES,
                label_visibility="collapsed",
            )

            st.markdown("---")
            if st.button("Refresh dashboard", use_container_width=True):
                st.rerun()

            st.markdown("---")
            st.caption("COMPANY LENS")
            st.caption(f"Version {APP_VERSION}")
            st.caption("MongoDB-backed intelligence")

        try:
            if selected_page == "Overview":
                render_overview(db)
            elif selected_page == "Company Explorer":
                render_company_explorer(db)
            elif selected_page == "Financial Intelligence":
                render_financial_intelligence(db, symbol)
            elif selected_page == "Anomaly Detection":
                render_anomaly_detection(db, symbol)
            elif selected_page == "Strategic Intelligence":
                render_strategic_intelligence(db, symbol)
            elif selected_page == "Opportunity Radar":
                render_opportunity_radar(db, symbol)
            elif selected_page == "Intelligence Scorecard":
                render_scorecard(db, symbol)
            elif selected_page == "Evidence Explorer":
                render_evidence_explorer(db, symbol)
            elif selected_page == "AI Research":
                render_ai_research(db, symbol)
            elif selected_page == "Operations Centre":
                render_operations(db, symbol)

        except Exception as page_error:
            st.error(
                f"{selected_page} could not load its report view. "
                "The read-only source-data workspace is still available below."
            )
            st.exception(page_error)

        if selected_page not in {"Overview", "Company Explorer"}:
            try:
                render_live_data_workspace(db, symbol)
            except Exception as data_error:
                st.warning("The live data workspace could not be loaded.")
                st.exception(data_error)

        render_footer()

    except Exception as exc:
        st.error("The dashboard encountered an error while loading data.")
        st.exception(exc)

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    main()
