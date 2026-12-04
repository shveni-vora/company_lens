
"""
Company Lens — Premium Visual Design System
Version: 2.0.0

Design direction:
Premium financial intelligence terminal
Midnight navy · Slate · Jade · Amber
"""

MODULE_VERSION = "2.0.0"

CUSTOM_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');

:root {
    --cl-bg: #0B1421;
    --cl-sidebar: #0A111D;
    --cl-surface: #121F30;
    --cl-surface-raised: #17263A;
    --cl-surface-hover: #1B2D43;
    --cl-border: rgba(170, 190, 213, 0.13);
    --cl-border-strong: rgba(170, 190, 213, 0.22);

    --cl-text: #F2F5F9;
    --cl-muted: #9AAABD;
    --cl-subtle: #70839A;

    --cl-jade: #42D6AE;
    --cl-jade-soft: rgba(66, 214, 174, 0.11);
    --cl-amber: #F0BD75;
    --cl-blue: #8DBCF2;
    --cl-red: #F18484;

    --cl-radius: 16px;
    --cl-shadow: 0 12px 35px rgba(0, 0, 0, 0.16);
}

/* --------------------------------------------------
   GLOBAL FOUNDATION
-------------------------------------------------- */

html, body, [class*="css"] {
    font-family: 'DM Sans', sans-serif;
}

.stApp {
    background:
        radial-gradient(
            ellipse at 85% -10%,
            rgba(66, 214, 174, 0.075),
            transparent 34%
        ),
        linear-gradient(180deg, #0B1421 0%, #0D1827 100%);
    color: var(--cl-text);
}

[data-testid="stHeader"] {
    background: rgba(11, 20, 33, 0.78);
}

[data-testid="stToolbar"] {
    right: 1rem;
}

.block-container {
    max-width: 1540px;
    padding-top: 2.35rem;
    padding-bottom: 3.5rem;
    padding-left: 3rem;
    padding-right: 3rem;
}

/* --------------------------------------------------
   TYPOGRAPHY
-------------------------------------------------- */

h1, h2, h3, h4 {
    font-family: 'Manrope', sans-serif !important;
    color: var(--cl-text) !important;
    letter-spacing: -0.035em;
}

h1 {
    font-size: clamp(2rem, 3.2vw, 2.75rem) !important;
    font-weight: 800 !important;
    line-height: 1.14 !important;
    margin-top: 0.1rem !important;
    margin-bottom: 0.7rem !important;
}

h2 {
    font-size: 1.55rem !important;
    font-weight: 750 !important;
}

h3 {
    font-size: 1.12rem !important;
    font-weight: 700 !important;
}

h4 {
    font-size: 1rem !important;
    font-weight: 700 !important;
}

p, li, label {
    color: var(--cl-text);
}

small, .stCaption {
    color: var(--cl-muted) !important;
}

[data-testid="stMarkdownContainer"] p {
    line-height: 1.65;
}

/* --------------------------------------------------
   SIDEBAR
-------------------------------------------------- */

[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #0A111D 0%, #0D1826 100%);
    border-right: 1px solid var(--cl-border);
}

[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.45rem;
}

[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] {
    color: var(--cl-muted);
}

[data-testid="stSidebar"] hr {
    border-color: var(--cl-border);
    margin-top: 1.2rem;
    margin-bottom: 1.2rem;
}

[data-testid="stSidebar"] [data-testid="stRadio"] > label {
    display: none;
}

[data-testid="stSidebar"] [data-testid="stRadio"] div[role="radiogroup"] {
    gap: 5px;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 8px 11px;
    transition: all 0.18s ease;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:hover {
    background: rgba(255,255,255,0.045);
    border-color: var(--cl-border);
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {
    background: rgba(66, 214, 174, 0.10);
    border-color: rgba(66, 214, 174, 0.22);
}

[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) p {
    color: var(--cl-jade) !important;
    font-weight: 700;
}

[data-testid="stSidebar"] [data-testid="stRadio"] label p {
    font-size: 0.88rem;
    font-weight: 500;
}

/* --------------------------------------------------
   BRAND
-------------------------------------------------- */

.cl-brand {
    display: flex;
    align-items: center;
    gap: 12px;
    padding: 5px 0 26px;
}

.cl-brand-mark {
    width: 43px;
    height: 43px;
    border-radius: 13px;
    display: flex;
    align-items: center;
    justify-content: center;
    color: #071A17;
    font-family: 'Manrope', sans-serif;
    font-size: 24px;
    font-weight: 800;
    background: linear-gradient(145deg, #66E6C2, #29B992);
    box-shadow: 0 7px 24px rgba(66, 214, 174, 0.19);
}

.cl-brand-name {
    font-family: 'Manrope', sans-serif;
    font-size: 17px;
    font-weight: 800;
    letter-spacing: -0.6px;
    color: #F3F6FA;
}

.cl-brand-sub {
    color: #8295AA;
    font-size: 9px;
    letter-spacing: 1.55px;
    text-transform: uppercase;
    margin-top: 3px;
}

/* --------------------------------------------------
   PAGE HEADERS
-------------------------------------------------- */

.cl-eyebrow {
    color: var(--cl-jade);
    text-transform: uppercase;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 2px;
    margin-bottom: 10px;
}

.cl-page-subtitle {
    color: var(--cl-muted);
    font-size: 0.94rem;
    line-height: 1.65;
    max-width: 850px;
    margin-top: 0;
    margin-bottom: 1.8rem;
}

/* --------------------------------------------------
   HERO
-------------------------------------------------- */

.cl-hero {
    position: relative;
    overflow: hidden;
    background:
        radial-gradient(
            circle at 88% 22%,
            rgba(66, 214, 174, 0.17),
            transparent 27%
        ),
        linear-gradient(120deg, #192D43 0%, #142338 58%, #122438 100%);
    border: 1px solid rgba(66, 214, 174, 0.20);
    border-radius: 21px;
    padding: 31px 34px;
    margin: 0.4rem 0 1.7rem;
    box-shadow: var(--cl-shadow);
}

.cl-hero:after {
    content: "◈";
    position: absolute;
    right: 6%;
    top: 50%;
    transform: translateY(-50%);
    color: rgba(66, 214, 174, 0.10);
    font-size: 118px;
    line-height: 1;
    pointer-events: none;
}

.cl-hero-title {
    position: relative;
    z-index: 1;
    font-family: 'Manrope', sans-serif;
    font-size: clamp(26px, 3vw, 38px);
    line-height: 1.16;
    font-weight: 800;
    letter-spacing: -1.4px;
    color: #F5F8FB;
}

.cl-hero-description {
    position: relative;
    z-index: 1;
    color: #B0C0CF;
    font-size: 13px;
    margin-top: 11px;
    max-width: 620px;
    line-height: 1.75;
}

/* --------------------------------------------------
   PANELS
-------------------------------------------------- */

.cl-panel {
    background: linear-gradient(145deg, #15253A, #111F31);
    border: 1px solid var(--cl-border);
    border-radius: var(--cl-radius);
    padding: 21px;
    margin-bottom: 16px;
    box-shadow: 0 8px 25px rgba(0, 0, 0, 0.10);
}

.cl-panel-title {
    font-family: 'Manrope', sans-serif;
    font-weight: 750;
    font-size: 15px;
    color: #F2F5F9;
    margin-bottom: 5px;
}

.cl-panel-subtitle {
    color: var(--cl-muted);
    font-size: 12px;
    line-height: 1.6;
    margin-bottom: 16px;
}

.cl-divider {
    height: 1px;
    background: var(--cl-border);
    margin: 19px 0;
}

/* --------------------------------------------------
   KPI CARDS
-------------------------------------------------- */

.cl-kpi {
    background:
        radial-gradient(
            circle at 100% 0%,
            rgba(66, 214, 174, 0.075),
            transparent 35%
        ),
        linear-gradient(145deg, #17283D, #122135);
    border: 1px solid var(--cl-border);
    border-radius: 15px;
    padding: 19px 19px 17px;
    min-height: 126px;
    position: relative;
    overflow: hidden;
    transition: transform 0.18s ease, border-color 0.18s ease;
}

.cl-kpi:hover {
    transform: translateY(-2px);
    border-color: var(--cl-border-strong);
}

.cl-kpi-label {
    font-size: 10px;
    color: #A9B8C8;
    text-transform: uppercase;
    letter-spacing: 1.15px;
    font-weight: 700;
}

.cl-kpi-value {
    font-family: 'Manrope', sans-serif;
    font-size: clamp(24px, 2.1vw, 31px);
    font-weight: 800;
    letter-spacing: -1.1px;
    color: #F5F8FB;
    margin-top: 13px;
    line-height: 1.15;
    overflow-wrap: anywhere;
}

.cl-kpi-caption {
    color: #8FA2B7;
    font-size: 11px;
    margin-top: 8px;
}

/* --------------------------------------------------
   STATUS PILLS
-------------------------------------------------- */

.cl-status {
    display: inline-block;
    padding: 5px 9px;
    border-radius: 20px;
    font-size: 9px;
    font-weight: 750;
    letter-spacing: 0.65px;
    text-transform: uppercase;
}

.cl-status-good {
    color: #65E0BB;
    background: rgba(66, 214, 174, 0.12);
}

.cl-status-warn {
    color: #F0BD75;
    background: rgba(240, 189, 117, 0.13);
}

.cl-status-bad {
    color: #F18484;
    background: rgba(241, 132, 132, 0.13);
}

.cl-status-neutral {
    color: #AFC1D4;
    background: rgba(175, 193, 212, 0.10);
}

/* --------------------------------------------------
   STREAMLIT METRICS
-------------------------------------------------- */

div[data-testid="stMetric"] {
    background: linear-gradient(145deg, #17283D, #132236);
    border: 1px solid var(--cl-border);
    padding: 15px 17px;
    border-radius: 14px;
    min-height: 100px;
}

div[data-testid="stMetricLabel"] {
    color: #A8B8C8;
    font-size: 0.8rem;
}

div[data-testid="stMetricValue"] {
    color: #F4F7FA;
    font-family: 'Manrope', sans-serif;
    font-weight: 800;
}

div[data-testid="stMetricDelta"] {
    font-size: 0.76rem;
}

/* --------------------------------------------------
   BUTTONS
-------------------------------------------------- */

.stButton > button,
.stDownloadButton > button {
    border-radius: 10px;
    border: 1px solid rgba(66, 214, 174, 0.30);
    background: rgba(66, 214, 174, 0.10);
    color: #78E3C4;
    font-weight: 650;
    padding: 0.52rem 1rem;
    transition: all 0.18s ease;
}

.stButton > button:hover,
.stDownloadButton > button:hover {
    background: rgba(66, 214, 174, 0.19);
    border-color: var(--cl-jade);
    color: #FFFFFF;
    transform: translateY(-1px);
}

.stButton > button:focus,
.stDownloadButton > button:focus {
    box-shadow: 0 0 0 2px rgba(66, 214, 174, 0.18);
}

/* --------------------------------------------------
   INPUTS
-------------------------------------------------- */

.stTextInput input,
.stTextArea textarea,
.stNumberInput input {
    background: #142337;
    border: 1px solid var(--cl-border);
    color: #F1F4F7;
    border-radius: 10px;
}

.stTextInput input:focus,
.stTextArea textarea:focus,
.stNumberInput input:focus {
    border-color: rgba(66, 214, 174, 0.60);
    box-shadow: 0 0 0 1px rgba(66, 214, 174, 0.15);
}

.stSelectbox div[data-baseweb="select"],
.stMultiSelect div[data-baseweb="select"] {
    background: #142337;
    border-color: var(--cl-border);
    border-radius: 10px;
}

[data-baseweb="popover"] {
    background: #17283D;
}

[data-baseweb="menu"] {
    background: #17283D;
}

[data-baseweb="menu"] li {
    color: #F1F4F7;
}

/* --------------------------------------------------
   DATAFRAMES AND TABLES
-------------------------------------------------- */

[data-testid="stDataFrame"] {
    border: 1px solid var(--cl-border);
    border-radius: 13px;
    overflow: hidden;
}

[data-testid="stTable"] {
    border: 1px solid var(--cl-border);
    border-radius: 12px;
}

/* --------------------------------------------------
   EXPANDERS
-------------------------------------------------- */

[data-testid="stExpander"] {
    background: rgba(20, 35, 55, 0.75);
    border: 1px solid var(--cl-border);
    border-radius: 12px;
    margin-bottom: 8px;
}

[data-testid="stExpander"] summary {
    font-weight: 600;
    color: #EAF0F6;
}

[data-testid="stExpander"] summary:hover {
    color: var(--cl-jade);
}

/* --------------------------------------------------
   PROGRESS BARS
-------------------------------------------------- */

.stProgress > div > div > div > div {
    background: linear-gradient(90deg, #27AD8A, #55DDB8);
    border-radius: 20px;
}

.stProgress > div > div {
    background: rgba(255,255,255,0.08);
    border-radius: 20px;
}

/* --------------------------------------------------
   ALERTS AND MESSAGES
-------------------------------------------------- */

.stAlert {
    border-radius: 12px;
    border: 1px solid var(--cl-border);
}

[data-testid="stNotification"] {
    border-radius: 12px;
}

/* --------------------------------------------------
   CHARTS AND TABS
-------------------------------------------------- */

.stTabs [data-baseweb="tab-list"] {
    gap: 18px;
    border-bottom: 1px solid var(--cl-border);
}

.stTabs [data-baseweb="tab"] {
    color: #A8B8C8;
    font-weight: 600;
}

.stTabs [aria-selected="true"] {
    color: var(--cl-jade) !important;
}

/* --------------------------------------------------
   FOOTER
-------------------------------------------------- */

.cl-footer {
    color: #71869A;
    font-size: 10px;
    letter-spacing: 0.55px;
    border-top: 1px solid var(--cl-border);
    padding-top: 17px;
    margin-top: 38px;
    line-height: 1.8;
}

/* --------------------------------------------------
   SCROLLBAR AND CLEANUP
-------------------------------------------------- */

::-webkit-scrollbar {
    width: 7px;
    height: 7px;
}

::-webkit-scrollbar-track {
    background: #0B1421;
}

::-webkit-scrollbar-thumb {
    background: #30445B;
    border-radius: 10px;
}

::-webkit-scrollbar-thumb:hover {
    background: #48627D;
}

#MainMenu {
    visibility: hidden;
}

footer {
    visibility: hidden;
}

/* --------------------------------------------------
   RESPONSIVE
-------------------------------------------------- */

@media (max-width: 1100px) {
    .block-container {
        padding-left: 2rem;
        padding-right: 2rem;
    }
}

@media (max-width: 768px) {
    .block-container {
        padding-left: 1rem;
        padding-right: 1rem;
        padding-top: 1.4rem;
    }

    .cl-hero {
        padding: 22px;
    }

    .cl-hero:after {
        font-size: 75px;
        right: 4%;
    }

    .cl-panel {
        padding: 16px;
    }

    .cl-kpi {
        min-height: 110px;
        padding: 15px;
    }
}
</style>
"""


def apply_custom_styles():
    """Apply the Company Lens premium visual design system."""
    import streamlit as st
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
