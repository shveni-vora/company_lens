
"""
Company Lens - Strategic Change Tracker
Version: 1.4.0

Layout-aware analysis of consecutive annual reports.

Improvements:
- Reads original PDF files using PyMuPDF.
- Splits landscape PDF pages into left and right printed-page regions.
- Groups text blocks approximately by column.
- Evaluates contextual windows of up to three consecutive sentences.
- Allows topic and action terms to appear in nearby sentences.
- Retains auditor, financial and contents-page exclusions.
- Preserves page-level evidence traceability.
- Preserves previous MongoDB report versions.
"""

import hashlib
import os
import re
import tempfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import pymupdf as fitz
import requests

from database.mongodb import connect_to_mongodb
from database.project_scope import PROJECT_SCOPE_ID, get_project_symbols


# ---------------------------------------------------------
# 1. CONFIGURATION
# ---------------------------------------------------------

ANALYSIS_VERSION = "1.4.0"
REPORT_TYPE = "strategic_change_tracker"

MAX_EVIDENCE_PER_PERIOD = 6
MAX_EXCERPTS_PER_PAGE = 2
MAX_EXCERPT_CHARACTERS = 750

MIN_PAGE_CHARACTERS = 150
MIN_RELEVANCE_SCORE = 5
MAX_SENTENCE_WINDOW = 3

# Landscape annual-report pages often contain two printed
# pages side by side. Split only when the aspect ratio
# strongly indicates this layout.
LANDSCAPE_SPLIT_RATIO = 1.15

# Blocks with similar starting X coordinates are treated
# as belonging to the same approximate text column.
COLUMN_X_TOLERANCE_RATIO = 0.08


# ---------------------------------------------------------
# 2. CATEGORY-SPECIFIC EVIDENCE RULES
# ---------------------------------------------------------

STRATEGIC_CATEGORIES = {

    "business_expansion": {
        "strong_terms": [
            "capacity expansion",
            "commercial operations",
            "new markets",
            "market expansion",
            "greenfield project",
            "manufacturing capacity",
            "retail footprint",
            "store expansion",
            "new energy business",
            "new energy integration",
            "geographical expansion",
            "green energy giga complex",
            "solar pv manufacturing",
            "battery giga factory",
        ],
        "support_terms": [
            "new energy",
            "green energy",
            "production capacity",
            "business expansion",
            "new facility",
            "market presence",
            "manufacturing facility",
            "energy storage",
            "manufacturing operations",
        ],
        "action_terms": [
            "expanded",
            "launched",
            "commissioned",
            "established",
            "entered new markets",
            "increased capacity",
            "scaled up",
            "commenced commercial operations",
            "set up a new facility",
            "commenced operations",
            "is progressing",
            "under development",
            "is developing",
            "being developed",
            "began operations",
            "started operations",
            "construction commenced",
            "construction is underway",
            "procurement finalised",
            "procurement finalized",
            "deliveries commenced",
            "produced",
        ],
        "minimum_support_terms": 2,
    },

    "capital_allocation": {
        "strong_terms": [
            "capital expenditure",
            "capital allocation",
            "capital investment",
            "capital commitment",
            "investment programme",
            "investment program",
            "capex programme",
            "capex program",
            "debt reduction initiative",
            "strategic investment",
            "new energy investments",
        ],
        "support_terms": [
            "capex",
            "capital investment",
            "investment plan",
            "investment commitment",
            "funding requirement",
            "growth investment",
            "capital deployment",
            "capital expenditure",
            "investment",
        ],
        "action_terms": [
            "approved",
            "allocated",
            "committed",
            "deployed",
            "plans to invest",
            "announced an investment",
            "committed an investment",
            "invested in",
            "investment of",
            "capital expenditure of",
            "capex of",
            "reduced debt",
            "will invest",
            "earmarked",
            "announced plans to invest",
            "continues to invest",
            "continued investment",
            "is investing",
            "investments in",
        ],
        "minimum_support_terms": 2,
    },

    "strategic_priorities": {
        "strong_terms": [
            "strategic priorities",
            "long-term strategy",
            "business transformation",
            "strategic direction",
            "long term growth strategy",
            "strategic focus areas",
            "transformation strategy",
        ],
        "support_terms": [
            "business strategy",
            "growth strategy",
            "value creation",
            "long-term growth",
            "strategic objective",
            "strategic goals",
            "priority areas",
            "strategic alignment",
        ],
        "action_terms": [
            "prioritise",
            "prioritize",
            "transform",
            "accelerate",
            "reposition",
            "realign",
            "shift towards",
            "shift toward",
            "focus on",
            "strengthen",
            "undertake a transformation",
            "continues to focus",
            "remain focused",
            "advancing",
            "strengthening",
        ],
        "minimum_support_terms": 2,
    },

    "technology_innovation": {
        "strong_terms": [
            "artificial intelligence",
            "generative ai",
            "digital transformation",
            "research and development",
            "research & development",
            "cloud computing",
            "automation technology",
            "technology innovation",
            "digital infrastructure",
            "proprietary technology stack",
            "indigenous innovation",
            "ai governance",
            "5g architecture",
            "6g technology",
        ],
        "support_terms": [
            "digital platform",
            "technology",
            "innovation",
            "automation",
            "patents",
            "research",
            "data analytics",
            "machine learning",
            "advanced manufacturing",
            "technology-led",
            "deep technology",
        ],
        "action_terms": [
            "developed",
            "deployed",
            "implemented",
            "commercialised",
            "commercialized",
            "introduced",
            "patented",
            "integrated",
            "launched",
            "built",
            "rolled out",
            "advancing",
            "invested in",
            "established",
            "is developing",
            "continues to develop",
            "integrated into",
        ],
        "minimum_support_terms": 2,
    },

    "partnerships_acquisitions": {
        "strong_terms": [
            "strategic partnership",
            "joint venture",
            "strategic alliance",
            "business acquisition",
            "acquisition agreement",
            "technology partnership",
            "commercial partnership",
        ],
        "support_terms": [
            "partnership",
            "acquisition",
            "collaboration",
            "business alliance",
            "technology collaboration",
            "partnered with",
        ],
        "action_terms": [
            "entered into",
            "signed an agreement",
            "executed an agreement",
            "acquired",
            "completed the acquisition",
            "formed a joint venture",
            "established a joint venture",
            "announced a partnership",
            "entered a partnership",
            "partnered with",
            "completed the transaction",
            "signed a partnership",
            "acquired a",
            "acquisition of",
        ],
        "minimum_support_terms": 2,
    },

    "sustainability": {
        "strong_terms": [
            "net zero",
            "carbon neutrality",
            "decarbonisation",
            "decarbonization",
            "greenhouse gas emissions",
            "circular economy",
            "carbon emissions reduction",
            "renewable energy transition",
            "carbon reduction target",
            "net carbon zero",
            "industrial decarbonisation",
            "industrial decarbonization",
        ],
        "support_terms": [
            "sustainability",
            "renewable energy",
            "carbon emissions",
            "environmental responsibility",
            "greenhouse gas",
            "energy efficiency",
            "water conservation",
            "emissions reduction",
            "clean energy",
            "carbon capture",
            "low-carbon solutions",
        ],
        "action_terms": [
            "reduced",
            "recycled",
            "transitioned",
            "implemented",
            "achieved",
            "targeted",
            "committed",
            "adopted",
            "will reduce",
            "aims to reduce",
            "plans to achieve",
            "set a target",
            "advancing",
            "developing",
            "decarbonisation initiatives",
            "decarbonization initiatives",
            "continues to reduce",
            "is developing",
            "integrates",
            "expanding",
        ],
        "minimum_support_terms": 2,
    },

    "management_outlook": {
        "strong_terms": [
            "management outlook",
            "future priorities",
            "business outlook",
            "long-term outlook",
            "future growth plans",
            "growth opportunities",
            "future investment plans",
        ],
        "support_terms": [
            "going forward",
            "will continue",
            "remain focused",
            "future growth",
            "business opportunities",
            "future investment",
            "expansion plans",
        ],
        "action_terms": [
            "expects to",
            "anticipates",
            "plans to",
            "aims to",
            "targets",
            "intends to",
            "will invest",
            "will expand",
            "plans to expand",
            "will develop",
            "will launch",
            "continues to",
            "will strengthen",
            "will focus",
        ],
        "minimum_support_terms": 2,
    },
}


# ---------------------------------------------------------
# 3. EXCLUSION RULES
# ---------------------------------------------------------

EXCLUDED_PAGE_PATTERNS = [
    r"independent auditor.{0,15}report",
    r"report of the independent auditor",
    r"basis for opinion",
    r"key audit matters",
    r"auditor.{0,15}responsibilit",
    r"opinion on the financial statements",
    r"statutory auditor",
    r"secretarial auditor",
]

EXCLUDED_SENTENCE_PATTERNS = [
    r"\baverage capital employed\b",
    r"\breturn on capital employed\b",
    r"\bdebt[- ]equity ratio\b",
    r"\bearnings per share\b",
    r"\bprofit before tax\b",
    r"\bstatement of profit and loss\b",
    r"\bstatement of changes in equity\b",
    r"\bnotes forming part of",
    r"\bnotes to the financial statements",
    r"\bstandalone balance sheet\b",
    r"\bconsolidated balance sheet\b",
    r"\baccounting policies\b",
    r"\bcontingent liabilities\b",
    r"\brelated party disclosures\b",
    r"\bstatutory disclosures\b",
]

CONTENTS_INDICATORS = [
    "table of contents",
    "reporting suite",
    "integrated annual report",
    "independent assurance",
    "click here to join",
]

STRATEGIC_SECTION_INDICATORS = [
    "management discussion",
    "management discussion and analysis",
    "business review",
    "strategy and outlook",
    "our strategy",
    "strategic priorities",
    "chairman's message",
    "chairman message",
    "leadership message",
    "business overview",
    "future outlook",
    "sustainability report",
    "business responsibility",
    "research and development",
]


# ---------------------------------------------------------
# 4. TEXT UTILITIES
# ---------------------------------------------------------

def normalize_text(text):
    """Normalize whitespace and common PDF line-break hyphenation."""
    text = text or ""

    text = re.sub(
        r"(?<=\w)-\s*\n\s*(?=\w)",
        "",
        text
    )

    return re.sub(r"\s+", " ", text).strip()


def find_term_matches(text, terms):
    """Return distinct case-insensitive term matches."""
    matches = []

    for term in terms:
        pattern = (
            r"(?<!\w)"
            + re.escape(term)
            + r"(?!\w)"
        )

        if re.search(pattern, text, re.IGNORECASE):
            matches.append(term)

    return matches


def split_into_sentences(text):
    """Split a text block into approximate sentences."""
    text = normalize_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?])\s+(?=[A-Z0-9“\"'])",
        text
    )

    return [
        sentence.strip()
        for sentence in sentences
        if len(sentence.strip()) >= 25
    ]


def is_excluded_sentence(sentence):
    """Identify financial or statutory passages."""
    return any(
        re.search(pattern, sentence, re.IGNORECASE)
        for pattern in EXCLUDED_SENTENCE_PATTERNS
    )


def is_excluded_page(text):
    """Identify pages dominated by auditor-report content."""
    lower_text = text.lower()

    matches = sum(
        1
        for pattern in EXCLUDED_PAGE_PATTERNS
        if re.search(pattern, lower_text)
    )

    return matches >= 2


def calculate_contents_penalty(text):
    """Calculate a penalty for contents and navigation pages."""
    lower_text = text.lower()

    indicator_count = sum(
        1
        for indicator in CONTENTS_INDICATORS
        if indicator in lower_text
    )

    page_reference_count = len(
        re.findall(r"\bpage\s+\d{1,3}\b", lower_text)
    )

    penalty = 0

    if "table of contents" in lower_text:
        penalty += 4

    if indicator_count >= 3:
        penalty += 2

    if page_reference_count >= 8:
        penalty += 2

    return penalty


def has_strategic_section_context(text):
    """Check for strategic narrative section indicators."""
    lower_text = text.lower()

    return any(
        indicator in lower_text
        for indicator in STRATEGIC_SECTION_INDICATORS
    )


# ---------------------------------------------------------
# 5. PDF FILE VALIDATION
# ---------------------------------------------------------

def calculate_file_sha256(file_path):
    """Calculate the SHA256 hash of a local PDF."""
    digest = hashlib.sha256()

    with open(file_path, "rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024),
            b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def resolve_pdf_path(report):
    """
    Resolve a hash-verified annual-report PDF.

    Prefer the local path when available. For portable deployments where
    MongoDB contains a machine-specific path, download the original NSE
    source PDF into a SHA-256-named temporary cache and verify it before use.
    """
    expected_hash = report.get("sha256")
    if not expected_hash:
        raise ValueError(
            f"No SHA256 recorded for {report.get('financial_year')}."
        )
    expected_hash = str(expected_hash).lower()

    stored_path = report.get("local_path")
    if stored_path:
        project_root = Path(__file__).resolve().parents[1]
        pdf_path = Path(stored_path)
        if not pdf_path.is_absolute():
            pdf_path = project_root / pdf_path
        pdf_path = pdf_path.resolve()

        if pdf_path.is_file():
            actual_hash = calculate_file_sha256(pdf_path).lower()
            if actual_hash != expected_hash:
                raise ValueError(
                    f"SHA256 mismatch for {report.get('financial_year')}. "
                    "The local PDF does not match the MongoDB filing record."
                )
            return pdf_path

    document_url = report.get("document_url")
    parsed_url = urlparse(str(document_url or ""))
    hostname = (parsed_url.hostname or "").lower()
    if (
        parsed_url.scheme != "https"
        or not (hostname == "nseindia.com" or hostname.endswith(".nseindia.com"))
    ):
        raise ValueError(
            f"No usable local PDF and no approved HTTPS NSE source URL for "
            f"{report.get('financial_year')}."
        )

    cache_dir = Path(tempfile.gettempdir()) / "company_lens_annual_reports"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_pdf = cache_dir / f"{expected_hash}.pdf"

    if cached_pdf.is_file():
        if calculate_file_sha256(cached_pdf).lower() == expected_hash:
            return cached_pdf
        cached_pdf.unlink(missing_ok=True)

    temporary_path = None
    digest = hashlib.sha256()
    total_bytes = 0
    max_download_bytes = 150 * 1024 * 1024

    try:
        response = requests.get(
            document_url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (compatible; CompanyLens/1.0; "
                    "+https://github.com/shveni-vora/company_lens)"
                ),
                "Accept": "application/pdf,*/*;q=0.8",
            },
            stream=True,
            timeout=(15, 90),
        )
        response.raise_for_status()

        with tempfile.NamedTemporaryFile(
            mode="wb",
            suffix=".part",
            prefix="company_lens_",
            dir=cache_dir,
            delete=False,
        ) as handle:
            temporary_path = Path(handle.name)
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                total_bytes += len(chunk)
                if total_bytes > max_download_bytes:
                    raise ValueError(
                        "Annual-report PDF exceeds the 150 MB download safety limit."
                    )
                digest.update(chunk)
                handle.write(chunk)

        if total_bytes == 0:
            raise ValueError("The annual-report source returned an empty file.")

        if digest.hexdigest().lower() != expected_hash:
            raise ValueError(
                f"Downloaded annual report SHA256 mismatch for "
                f"{report.get('financial_year')}."
            )

        os.replace(temporary_path, cached_pdf)
        temporary_path = None
        return cached_pdf

    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


# 6. PAGE REGIONS AND TEXT BLOCKS
# ---------------------------------------------------------

def get_page_regions(page):
    """
    Split a landscape page into two regions.

    Portrait pages are treated as one region.
    """
    rect = page.rect

    if rect.width / rect.height >= LANDSCAPE_SPLIT_RATIO:
        midpoint = rect.x0 + rect.width / 2

        return [
            (
                "left",
                fitz.Rect(
                    rect.x0,
                    rect.y0,
                    midpoint,
                    rect.y1
                )
            ),
            (
                "right",
                fitz.Rect(
                    midpoint,
                    rect.y0,
                    rect.x1,
                    rect.y1
                )
            ),
        ]

    return [
        ("full", rect)
    ]


def extract_text_blocks(page, region):
    """Extract non-empty text blocks within one page region."""
    raw_blocks = page.get_text(
        "blocks",
        clip=region,
        sort=True
    )

    blocks = []

    for block in raw_blocks:
        if len(block) < 7:
            continue

        x0, y0, x1, y1, text, block_number, block_type = block[:7]

        # Ignore images and non-text blocks.
        if block_type != 0:
            continue

        text = normalize_text(text)

        if len(text) < 10:
            continue

        blocks.append({
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "text": text,
            "block_number": block_number,
        })

    return blocks


def group_blocks_into_columns(blocks, region):
    """
    Group blocks by approximate horizontal starting position.

    This prevents text from separate columns from being joined
    merely because they appear close together vertically.
    """
    if not blocks:
        return []

    tolerance = region.width * COLUMN_X_TOLERANCE_RATIO

    sorted_blocks = sorted(
        blocks,
        key=lambda item: (item["x0"], item["y0"])
    )

    columns = []

    for block in sorted_blocks:
        selected_column = None

        for column in columns:
            if abs(
                block["x0"] - column["anchor_x"]
            ) <= tolerance:
                selected_column = column
                break

        if selected_column is None:
            selected_column = {
                "anchor_x": block["x0"],
                "blocks": [],
            }

            columns.append(selected_column)

        selected_column["blocks"].append(block)

    for column in columns:
        column["blocks"].sort(
            key=lambda item: (item["y0"], item["x0"])
        )

    columns.sort(
        key=lambda item: item["anchor_x"]
    )

    return columns


# ---------------------------------------------------------
# 7. CONTEXTUAL PASSAGE WINDOWS
# ---------------------------------------------------------

def build_sentence_records(columns):
    """
    Convert column blocks into ordered sentence records.

    Sentences from adjacent blocks in the same column can
    be considered together. Different columns are never joined.
    """
    records = []

    for column_index, column in enumerate(columns):
        for block in column["blocks"]:
            sentences = split_into_sentences(
                block["text"]
            )

            for sentence in sentences:
                records.append({
                    "sentence": sentence,
                    "column_index": column_index,
                    "block_number": block["block_number"],
                    "bbox": [
                        block["x0"],
                        block["y0"],
                        block["x1"],
                        block["y1"],
                    ],
                })

    return records


def build_context_windows(columns):
    """Build windows of up to three consecutive sentences."""
    windows = []

    for column_index, column in enumerate(columns):
        sentence_records = []

        for block in column["blocks"]:
            for sentence in split_into_sentences(
                block["text"]
            ):
                sentence_records.append({
                    "sentence": sentence,
                    "block_number": block["block_number"],
                    "bbox": [
                        block["x0"],
                        block["y0"],
                        block["x1"],
                        block["y1"],
                    ],
                })

        for start in range(len(sentence_records)):
            for window_size in range(
                1,
                MAX_SENTENCE_WINDOW + 1
            ):
                end = start + window_size

                if end > len(sentence_records):
                    break

                selected = sentence_records[start:end]

                # Do not bridge over excluded financial or
                # statutory sentences.
                if any(
                    is_excluded_sentence(item["sentence"])
                    for item in selected
                ):
                    continue

                passage = " ".join(
                    item["sentence"]
                    for item in selected
                )

                if len(passage) < 40:
                    continue

                windows.append({
                    "passage": passage,
                    "column_index": column_index,
                    "block_numbers": list(dict.fromkeys(
                        item["block_number"]
                        for item in selected
                    )),
                    "bounding_boxes": [
                        item["bbox"]
                        for item in selected
                    ],
                })

    return windows


# ---------------------------------------------------------
# 8. CATEGORY PASSAGE QUALIFICATION
# ---------------------------------------------------------

def evaluate_passage_window(passage, category, rules):
    """
    Evaluate a contextual passage window.

    Topic and action indicators may occur in different
    sentences within the same local passage.
    """
    if is_excluded_sentence(passage):
        return None

    strong_matches = find_term_matches(
        passage,
        rules["strong_terms"]
    )

    support_matches = find_term_matches(
        passage,
        rules["support_terms"]
    )

    action_matches = find_term_matches(
        passage,
        rules["action_terms"]
    )

    enough_topic_context = (
        bool(strong_matches)
        or len(support_matches) >= rules["minimum_support_terms"]
    )

    if not enough_topic_context or not action_matches:
        return None

    score = (
        len(strong_matches) * 4
        + len(support_matches) * 2
        + len(action_matches) * 2
    )

    return {
        "passage": passage,
        "strong_matches": strong_matches,
        "support_matches": support_matches,
        "action_matches": action_matches,
        "score": score,
    }


def select_passage_excerpts(qualified_passages):
    """Select the strongest unique passages."""
    ordered = sorted(
        qualified_passages,
        key=lambda item: item["score"],
        reverse=True
    )

    selected = []
    seen = set()

    for item in ordered:
        excerpt = normalize_text(item["passage"])

        if len(excerpt) > MAX_EXCERPT_CHARACTERS:
            excerpt = (
                excerpt[:MAX_EXCERPT_CHARACTERS]
                .rsplit(" ", 1)[0]
                + "..."
            )

        key = excerpt.lower()

        if key in seen:
            continue

        seen.add(key)

        selected.append({
            "excerpt": excerpt,
            "score": item["score"],
            "strong_matches": item["strong_matches"],
            "support_matches": item["support_matches"],
            "action_matches": item["action_matches"],
        })

        if len(selected) >= MAX_EXCERPTS_PER_PAGE:
            break

    return selected


def evaluate_page_region(
    region_text,
    columns,
    report,
    pdf_page_number,
    region_name,
):
    """Evaluate one printed-page region for every category."""
    if len(region_text) < MIN_PAGE_CHARACTERS:
        return {}

    if is_excluded_page(region_text):
        return {}

    contents_penalty = calculate_contents_penalty(
        region_text
    )

    if contents_penalty >= 4:
        return {}

    windows = build_context_windows(columns)

    section_context = has_strategic_section_context(
        region_text
    )

    results = {}

    for category, rules in STRATEGIC_CATEGORIES.items():
        qualified = []
        seen_passages = set()

        for window in windows:
            result = evaluate_passage_window(
                window["passage"],
                category,
                rules
            )

            if not result:
                continue

            passage_key = normalize_text(
                result["passage"]
            ).lower()

            if passage_key in seen_passages:
                continue

            seen_passages.add(passage_key)

            result["block_numbers"] = window["block_numbers"]
            result["bounding_boxes"] = window["bounding_boxes"]

            qualified.append(result)

        if not qualified:
            continue

        strong_matches = list(dict.fromkeys(
            term
            for item in qualified
            for term in item["strong_matches"]
        ))

        support_matches = list(dict.fromkeys(
            term
            for item in qualified
            for term in item["support_matches"]
        ))

        action_matches = list(dict.fromkeys(
            term
            for item in qualified
            for term in item["action_matches"]
        ))

        raw_score = sum(
            item["score"]
            for item in qualified
        )

        if section_context:
            raw_score += 1

        relevance_score = max(
            0,
            raw_score - contents_penalty
        )

        if relevance_score < MIN_RELEVANCE_SCORE:
            continue

        selected_excerpts = select_passage_excerpts(
            qualified
        )

        if not selected_excerpts:
            continue

        evidence_strength = (
            "high"
            if (
                relevance_score >= 12
                and bool(strong_matches)
                and bool(action_matches)
            )
            else "moderate"
        )

        results[category] = {
            "category": category,
            "company_symbol": report.get("company_symbol"),
            "financial_year": report.get("financial_year"),

            "document_sha256": report.get("sha256"),
            "document_url": report.get("document_url"),

            "pdf_page_number": pdf_page_number,
            "page_number_convention": "1-based physical PDF page",
            "pdf_page_region": region_name,

            "matched_terms": list(dict.fromkeys(
                strong_matches + support_matches
            )),

            "strong_matched_terms": strong_matches,
            "supporting_matched_terms": support_matches,
            "action_indicators": action_matches,

            "match_count": len(set(
                strong_matches + support_matches
            )),

            "raw_relevance_score": raw_score,
            "contents_penalty": contents_penalty,
            "relevance_score": relevance_score,

            "evidence_strength": evidence_strength,
            "strategic_section_context": section_context,

            "qualified_passage_count": len(qualified),

            "source_excerpts": [
                item["excerpt"]
                for item in selected_excerpts
            ],

            "passage_details": selected_excerpts,

            "extraction_engine": "PyMuPDF",
            "evidence_method": "layout_aware_context_windows_v1.4",
        }

    return results


# ---------------------------------------------------------
# 9. ANNUAL REPORT LOADING AND VALIDATION
# ---------------------------------------------------------

def load_annual_reports(db, company_symbol):
    """Load one cohort company's extracted annual reports chronologically."""
    reports = list(
        db.filings.find({
            "company_symbol": company_symbol,
            "filing_type": "annual_report",
            "extraction_status": "completed",
            "sha256": {
                "$exists": True,
                "$ne": None,
            },
        })
    )

    reports.sort(
        key=lambda item: item.get("financial_year", "")
    )

    if len(reports) < 2:
        raise ValueError(
            "At least two extracted annual reports are required."
        )

    return reports


def validate_stored_document_pages(db, report):
    """
    Validate MongoDB page records against the filing metadata.

    Analysis itself uses the original PDF, not flattened
    MongoDB page text.
    """
    pages = list(
        db.document_pages.find({
            "company_symbol": report.get("company_symbol"),
            "document_sha256": report.get("sha256"),
        }).sort("page_number", 1)
    )

    expected_pages = report.get("page_count")

    if not pages:
        raise ValueError(
            f"No stored document pages for "
            f"{report.get('financial_year')}."
        )

    if expected_pages and len(pages) != expected_pages:
        raise ValueError(
            f"Page count mismatch for "
            f"{report.get('financial_year')}: "
            f"expected {expected_pages}, found {len(pages)}."
        )

    actual_numbers = [
        page.get("page_number")
        for page in pages
    ]

    expected_numbers = list(
        range(1, len(pages) + 1)
    )

    if actual_numbers != expected_numbers:
        raise ValueError(
            f"Unexpected page numbering for "
            f"{report.get('financial_year')}."
        )

    return len(pages)


# ---------------------------------------------------------
# 10. LAYOUT-AWARE REPORT ANALYSIS
# ---------------------------------------------------------

def analyze_report_pdf(report):
    """Analyse all PDF pages using layout-aware extraction."""
    pdf_path = resolve_pdf_path(report)

    category_evidence = {
        category: []
        for category in STRATEGIC_CATEGORIES
    }

    stats = {
        "pdf_path": str(pdf_path),
        "physical_pages": 0,
        "page_regions": 0,
        "text_blocks": 0,
        "approximate_columns": 0,
        "candidate_passage_windows": 0,
        "regions_with_evidence": 0,
    }

    with fitz.open(pdf_path) as document:
        stats["physical_pages"] = len(document)

        expected_pages = report.get("page_count")

        if expected_pages and len(document) != expected_pages:
            raise ValueError(
                f"PDF page count mismatch for "
                f"{report.get('financial_year')}: "
                f"MongoDB says {expected_pages}, "
                f"PDF contains {len(document)}."
            )

        for page_index in range(len(document)):
            page = document[page_index]

            pdf_page_number = page_index + 1

            for region_name, region_rect in get_page_regions(page):
                stats["page_regions"] += 1

                blocks = extract_text_blocks(
                    page,
                    region_rect
                )

                stats["text_blocks"] += len(blocks)

                if not blocks:
                    continue

                columns = group_blocks_into_columns(
                    blocks,
                    region_rect
                )

                stats["approximate_columns"] += len(columns)

                region_text = normalize_text(
                    " ".join(
                        block["text"]
                        for block in blocks
                    )
                )

                if len(region_text) < MIN_PAGE_CHARACTERS:
                    continue

                windows = build_context_windows(columns)

                stats["candidate_passage_windows"] += len(windows)

                evidence = evaluate_page_region(
                    region_text=region_text,
                    columns=columns,
                    report=report,
                    pdf_page_number=pdf_page_number,
                    region_name=region_name,
                )

                if evidence:
                    stats["regions_with_evidence"] += 1

                for category, item in evidence.items():
                    category_evidence[category].append(item)

    return category_evidence, stats


# ---------------------------------------------------------
# 11. EVIDENCE SUMMARIES
# ---------------------------------------------------------

def select_representative_evidence(evidence):
    """Select the strongest evidence regions for a period."""
    ordered = sorted(
        evidence,
        key=lambda item: (
            item.get("evidence_strength") == "high",
            item.get("relevance_score", 0),
            item.get("qualified_passage_count", 0),
        ),
        reverse=True
    )

    return ordered[:MAX_EVIDENCE_PER_PERIOD]


def summarize_evidence_strength(evidence):
    """
    Aggregate evidence levels.

    High:
      - At least two high-strength evidence regions, OR
      - One high-strength region with at least two strong terms.

    Moderate:
      - At least one qualifying evidence region.

    None:
      - No qualifying evidence regions.
    """
    high_pages = [
        item
        for item in evidence
        if item.get("evidence_strength") == "high"
    ]

    if len(high_pages) >= 2:
        level = "high"

    elif (
        len(high_pages) == 1
        and len(
            high_pages[0].get("strong_matched_terms", [])
        ) >= 2
    ):
        level = "high"

    elif evidence:
        level = "moderate"

    else:
        level = "none"

    return {
        "evidence_level": level,
        "evidence_page_count": len(evidence),
        "high_strength_page_count": len(high_pages),
        "moderate_strength_page_count": (
            len(evidence) - len(high_pages)
        ),
    }


# ---------------------------------------------------------
# 12. CONSERVATIVE CHANGE CLASSIFICATION
# ---------------------------------------------------------

def classify_change(previous_evidence, current_evidence):
    """Classify changes using aggregate evidence strength."""
    previous = summarize_evidence_strength(
        previous_evidence
    )

    current = summarize_evidence_strength(
        current_evidence
    )

    previous_level = previous["evidence_level"]
    current_level = current["evidence_level"]

    if current_level == "high" and previous_level == "none":
        return (
            "newly_observed_theme_candidate",
            "High-strength action-oriented evidence was detected "
            "in the newer report but not the previous report. "
            "Manual verification is required; this does not prove "
            "that the initiative is new."
        )

    if current_level == "moderate" and previous_level == "none":
        return (
            "insufficient_evidence_for_new_theme",
            "Relevant passages were detected in the newer report, "
            "but the evidence is not strong enough to classify "
            "the theme as newly observed."
        )

    if current_level != "none" and previous_level != "none":
        return (
            "recurring_theme_candidate",
            "Qualified evidence was detected in both reporting "
            "periods. This indicates recurring evidence of the "
            "topic, not necessarily an unchanged commitment."
        )

    if previous_level != "none" and current_level == "none":
        return (
            "not_detected_in_newer_report_requires_review",
            "Qualified passages were detected in the previous "
            "report but not the newer report. This does not prove "
            "that the initiative was reduced or discontinued."
        )

    return (
        "no_relevant_evidence_detected",
        "No passages met the current qualification criteria "
        "in either report. This is not proof that the topic "
        "is absent from the company's strategy."
    )


def build_comparison_findings(
    previous_report,
    current_report,
    previous_analysis,
    current_analysis,
):
    """Build evidence-backed findings for every category."""
    previous_year = previous_report["financial_year"]
    current_year = current_report["financial_year"]

    findings = []

    for category in STRATEGIC_CATEGORIES:
        previous_evidence = previous_analysis.get(
            category,
            []
        )

        current_evidence = current_analysis.get(
            category,
            []
        )

        classification, explanation = classify_change(
            previous_evidence,
            current_evidence
        )

        previous_strength = summarize_evidence_strength(
            previous_evidence
        )

        current_strength = summarize_evidence_strength(
            current_evidence
        )

        findings.append({
            "category": category,

            "previous_period": previous_year,
            "current_period": current_year,

            "classification": classification,
            "explanation": explanation,

            "previous_evidence_strength": previous_strength,
            "current_evidence_strength": current_strength,

            "previous_evidence_page_count": len(
                previous_evidence
            ),

            "current_evidence_page_count": len(
                current_evidence
            ),

            "previous_evidence": select_representative_evidence(
                previous_evidence
            ),

            "current_evidence": select_representative_evidence(
                current_evidence
            ),

            "review_required": True,
        })

    return findings


# ---------------------------------------------------------
# 13. REPORT GENERATION
# ---------------------------------------------------------

def build_report(
    previous_report,
    current_report,
    previous_analysis,
    current_analysis,
    previous_stats,
    current_stats,
):
    """Build one MongoDB-ready comparison report."""
    findings = build_comparison_findings(
        previous_report,
        current_report,
        previous_analysis,
        current_analysis,
    )

    classification_counts = dict(
        Counter(
            finding["classification"]
            for finding in findings
        )
    )

    previous_year = previous_report["financial_year"]
    current_year = current_report["financial_year"]

    return {
        "report_type": REPORT_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "scope": PROJECT_SCOPE_ID,
        "company_symbol": (
            current_report.get("company_symbol")
            or previous_report.get("company_symbol")
        ),

        "comparison_period": (
            f"{previous_year} vs {current_year}"
        ),

        "previous_period": previous_year,
        "current_period": current_year,

        "analysis_method": (
            "layout_aware_context_windows_v1.3"
        ),

        "input_validation_status": "passed",
        "report_status": "completed",

        "document_references": [
            {
                "financial_year": previous_year,
                "filing_title": previous_report.get(
                    "filing_title"
                ),
                "document_sha256": previous_report.get(
                    "sha256"
                ),
                "document_url": previous_report.get(
                    "document_url"
                ),
                "page_count": previous_report.get(
                    "page_count"
                ),
            },
            {
                "financial_year": current_year,
                "filing_title": current_report.get(
                    "filing_title"
                ),
                "document_sha256": current_report.get(
                    "sha256"
                ),
                "document_url": current_report.get(
                    "document_url"
                ),
                "page_count": current_report.get(
                    "page_count"
                ),
            },
        ],

        "processing_statistics": {
            previous_year: previous_stats,
            current_year: current_stats,
        },

        "summary": {
            "total_categories": len(findings),
            "classification_counts": classification_counts,
            "review_required_count": len(findings),
        },

        "findings": findings,

        "limitations": [
            "The analysis is deterministic and rule-based.",
            "Layout-aware extraction reduces column mixing but "
            "does not guarantee perfect reading order.",
            "Approximate column grouping may separate related "
            "blocks or group some unrelated blocks.",
            "Context windows can still contain unrelated nearby "
            "sentences.",
            "A recurring theme does not prove an unchanged "
            "strategic commitment.",
            "A newly observed theme candidate does not prove "
            "a new corporate initiative.",
            "A missing match does not prove that an initiative "
            "was discontinued.",
            "Evidence strength is a rule-based assessment, "
            "not a probability or audited confidence score.",
            "PDF page numbers are 1-based physical PDF page "
            "positions, not printed page numbers.",
            "This run analyzes the company symbol selected for the current "
            "execution; only companies with sufficient extracted annual "
            "reports can be compared.",
        ],

        "generated_at": datetime.now(timezone.utc),
    }


# ---------------------------------------------------------
# 14. MONGODB PERSISTENCE
# ---------------------------------------------------------

def save_report(db, report):
    """Upsert a report without overwriting older versions."""
    query = {
        "report_type": REPORT_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "company_symbol": report["company_symbol"],
        "comparison_period": report["comparison_period"],
    }

    report["updated_at"] = datetime.now(timezone.utc)

    result = db.intelligence_reports.update_one(
        query,
        {
            "$set": report,
            "$setOnInsert": {
                "created_at": datetime.now(timezone.utc)
            },
        },
        upsert=True
    )

    return result


# ---------------------------------------------------------
# 15. MAIN EXECUTION
# ---------------------------------------------------------

def _run_company_strategic_tracker(db, company_symbol, persist=True):
    """Analyze consecutive annual reports for one cohort company."""
    reports = load_annual_reports(db, company_symbol)
    analyzed_reports = []

    for report in reports:
        stored_page_count = validate_stored_document_pages(db, report)
        analysis, stats = analyze_report_pdf(report)
        analyzed_reports.append({
            "report": report,
            "analysis": analysis,
            "stats": stats,
            "stored_page_count": stored_page_count,
        })

    generated_reports = []
    for index in range(1, len(analyzed_reports)):
        previous = analyzed_reports[index - 1]
        current = analyzed_reports[index]
        comparison_report = build_report(
            previous["report"],
            current["report"],
            previous["analysis"],
            current["analysis"],
            previous["stats"],
            current["stats"],
        )
        if persist:
            save_report(db, comparison_report)
        generated_reports.append(comparison_report)

    return {
        "company_symbol": company_symbol,
        "status": "completed" if generated_reports else "insufficient_data",
        "annual_reports_analyzed": len(analyzed_reports),
        "comparisons_generated": len(generated_reports),
        "reports": generated_reports,
        "reason": (
            None if generated_reports
            else "At least two completed annual reports are required."
        ),
    }


def run_strategic_change_tracker(company_symbol=None, db=None, persist=True):
    """Run v1.4.0 for one company or the complete frozen 57-company cohort.

    When no symbol is supplied, every registered project company is handled
    independently. A missing PDF or insufficient annual-report history for
    one company does not prevent the remaining cohort from being processed.

    Pass an existing database and persist=False for a read-only preview.
    """
    client = None
    if db is None:
        client, db = connect_to_mongodb()

    try:
        cohort_symbols = get_project_symbols(db)
        selected_symbols = (
            [str(company_symbol).strip().upper()]
            if company_symbol else cohort_symbols
        )

        unknown = [
            symbol for symbol in selected_symbols
            if symbol not in set(cohort_symbols)
        ]
        if unknown:
            raise ValueError(
                "Strategic analysis is restricted to the frozen 57-company "
                f"cohort. Out-of-scope symbol(s): {', '.join(unknown)}"
            )

        print("\\n========== STRATEGIC CHANGE TRACKER ==========")
        print("Project cohort:", len(cohort_symbols))
        print("Companies selected:", len(selected_symbols))
        print("Analysis version:", ANALYSIS_VERSION)
        print("Method: Layout-aware contextual passage analysis")
        print("Persistence:", "enabled" if persist else "read-only")

        outcomes = []
        for index, symbol in enumerate(selected_symbols, start=1):
            print(f"\\n[{index}/{len(selected_symbols)}] {symbol}")
            try:
                outcome = _run_company_strategic_tracker(
                    db,
                    symbol,
                    persist=persist,
                )
            except ValueError as error:
                outcome = {
                    "company_symbol": symbol,
                    "status": "insufficient_data",
                    "annual_reports_analyzed": 0,
                    "comparisons_generated": 0,
                    "reports": [],
                    "reason": str(error),
                }
            except Exception as error:
                outcome = {
                    "company_symbol": symbol,
                    "status": "failed",
                    "annual_reports_analyzed": 0,
                    "comparisons_generated": 0,
                    "reports": [],
                    "reason": f"{type(error).__name__}: {error}",
                }
            outcomes.append(outcome)
            print(
                f"Status: {outcome['status']} · "
                f"annual reports: {outcome['annual_reports_analyzed']} · "
                f"comparisons: {outcome['comparisons_generated']}"
            )
            if outcome.get("reason"):
                print("Reason:", outcome["reason"])

        completed = sum(item["status"] == "completed" for item in outcomes)
        insufficient = sum(item["status"] == "insufficient_data" for item in outcomes)
        failed = sum(item["status"] == "failed" for item in outcomes)
        comparisons = sum(item["comparisons_generated"] for item in outcomes)

        summary = {
            "project_scope": PROJECT_SCOPE_ID,
            "cohort_companies": len(cohort_symbols),
            "companies_attempted": len(selected_symbols),
            "companies_completed": completed,
            "companies_insufficient_data": insufficient,
            "companies_failed": failed,
            "comparisons_generated": comparisons,
            "persisted": bool(persist),
            "company_results": outcomes,
        }

        print("\\n========== STRATEGIC TRACKER SUMMARY ==========")
        print("Companies attempted:", len(selected_symbols))
        print("Completed:", completed)
        print("Insufficient data:", insufficient)
        print("Failed:", failed)
        print("Comparisons generated:", comparisons)
        print("Persistence:", "enabled" if persist else "read-only")
        return summary

    finally:
        if client is not None:
            client.close()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Run Strategic Change Tracker for the 57-company cohort."
    )
    parser.add_argument(
        "--company",
        help="Optional in-scope NSE symbol. Omit to process the complete cohort.",
    )
    parser.add_argument(
        "--read-only",
        action="store_true",
        help="Build reports without writing them to MongoDB.",
    )
    args = parser.parse_args()
    run_strategic_change_tracker(
        company_symbol=args.company,
        persist=not args.read_only,
    )
