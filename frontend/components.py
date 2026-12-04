
"""
Company Lens — Reusable Premium UI Components
Version: 2.0.0
"""

from datetime import datetime
from html import escape

import streamlit as st

MODULE_VERSION = "2.0.0"


def render_brand():
    """Render the Company Lens sidebar identity."""
    st.markdown(
        """
        <div class="cl-brand">
            <div class="cl-brand-mark">C</div>
            <div>
                <div class="cl-brand-name">COMPANY LENS</div>
                <div class="cl-brand-sub">Corporate Intelligence</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_page_header(eyebrow, title, subtitle=None):
    """Render a consistent editorial page heading."""
    st.markdown(
        f"""
        <div class="cl-eyebrow">{escape(str(eyebrow))}</div>
        <h1>{escape(str(title))}</h1>
        <div class="cl-page-subtitle">
            {escape(str(subtitle or ""))}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_hero(title, description):
    """Render the overview hero section."""
    st.markdown(
        f"""
        <div class="cl-hero">
            <div class="cl-eyebrow">INTELLIGENCE OVERVIEW</div>
            <div class="cl-hero-title">{escape(str(title))}</div>
            <div class="cl-hero-description">
                {escape(str(description))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi(label, value, caption="", accent="jade"):
    """Render a premium KPI card."""
    accents = {
        "jade": "#42D6AE",
        "amber": "#F0BD75",
        "red": "#F18484",
        "blue": "#8DBCF2",
    }

    color = accents.get(accent, accents["jade"])

    st.markdown(
        f"""
        <div class="cl-kpi"
             style="border-top: 2px solid {color};">
            <div class="cl-kpi-label">
                {escape(str(label))}
            </div>
            <div class="cl-kpi-value">
                {escape(str(value))}
            </div>
            <div class="cl-kpi-caption">
                {escape(str(caption))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_panel_header(title, subtitle=None):
    """Render a reusable panel heading."""
    st.markdown(
        f"""
        <div class="cl-panel-title">
            {escape(str(title))}
        </div>
        <div class="cl-panel-subtitle">
            {escape(str(subtitle or ""))}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status(status):
    """Render a status pill with semantic styling."""
    status = str(status or "unknown").lower()

    good_statuses = {
        "completed",
        "validated",
        "active",
        "generated",
        "downloaded",
        "success",
    }

    warning_statuses = {
        "pending",
        "running",
        "watchlist",
        "insufficient_company_coverage",
        "partial",
    }

    bad_statuses = {
        "failed",
        "rejected",
        "error",
        "critical",
    }

    if status in good_statuses:
        css = "cl-status-good"
    elif status in warning_statuses:
        css = "cl-status-warn"
    elif status in bad_statuses:
        css = "cl-status-bad"
    else:
        css = "cl-status-neutral"

    display_status = escape(status.replace("_", " "))

    st.markdown(
        f'<span class="cl-status {css}">{display_status}</span>',
        unsafe_allow_html=True,
    )


def format_number(value, decimals=2):
    """Format a numeric value consistently."""
    try:
        return f"{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return "—"


def format_date(value):
    """Format date and datetime values for display."""
    if isinstance(value, datetime):
        return value.strftime("%d %b %Y · %H:%M")

    if value:
        return str(value)

    return "—"


def safe_text(value, default="—"):
    """Convert values safely to display text."""
    if value is None:
        return default

    return str(value)


def render_empty_state(title, description):
    """Render a polished empty state."""
    st.markdown(
        f"""
        <div class="cl-panel"
             style="text-align:center;padding:38px 22px;">
            <div style="
                font-size:32px;
                color:#42D6AE;
                margin-bottom:12px;
            ">◇</div>

            <div class="cl-panel-title">
                {escape(str(title))}
            </div>

            <div class="cl-panel-subtitle"
                 style="margin-top:9px;margin-bottom:0;">
                {escape(str(description))}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_document_link(url, label="Open source document"):
    """Display a safe link to an original source document."""
    if url and str(url).startswith(("https://", "http://")):
        safe_url = escape(str(url), quote=True)
        safe_label = escape(str(label))

        st.markdown(
            f'<a href="{safe_url}" target="_blank" '
            f'rel="noopener noreferrer">{safe_label} ↗</a>',
            unsafe_allow_html=True,
        )
    else:
        st.caption("Source URL unavailable.")


def render_json_details(title, data):
    """Keep technical report details available without dominating the page."""
    with st.expander(title, expanded=False):
        st.json(data, expanded=False)


def render_footer():
    """Render the platform footer."""
    st.markdown(
        """
        <div class="cl-footer">
            <strong>COMPANY LENS</strong>
            &nbsp;·&nbsp; CORPORATE INTELLIGENCE PLATFORM
            <br>
            Evidence-first insights
            &nbsp;·&nbsp; Source traceability
            &nbsp;·&nbsp; Responsible analytics
        </div>
        """,
        unsafe_allow_html=True,
    )
