
"""
Company Lens - Strategic Change Tracker
Version: 1.2.0

Compares strategic narratives across consecutive annual reports.

Version 1.2 improvements:
- Category-specific action requirements.
- Stronger qualification of strategic evidence.
- Exclusion of auditor and financial-statement contexts.
- More conservative treatment of capital allocation.
- More specific partnership and acquisition evidence.
- Sentence-level evidence extraction.
- Evidence-strength levels for each reporting period.
- Stronger requirements for newly observed themes.
- Evidence traceability and versioned MongoDB reports.

Important:
- This is a deterministic evidence-discovery engine.
- It does not prove that a company's strategy has changed.
- PDF page numbers are 1-based document page positions.
- The current pilot covers Reliance annual reports only.
"""

import re
from collections import Counter
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb


ANALYSIS_VERSION = "1.2.0"
COMPANY_SYMBOL = "RELIANCE"
REPORT_TYPE = "strategic_change_tracker"

MAX_EVIDENCE_PER_PERIOD = 6
MAX_EXCERPTS_PER_PAGE = 2
MIN_PAGE_CHARACTERS = 250
MIN_RELEVANCE_SCORE = 5
MAX_EXCERPT_CHARACTERS = 750


# ---------------------------------------------------------
# 1. CATEGORY-SPECIFIC EVIDENCE RULES
# ---------------------------------------------------------

# A qualifying passage must contain:
# - At least one action indicator.
# - Either a strong term or enough supporting terms.
#
# Generic financial or administrative terminology is
# deliberately excluded from strategic evidence rules.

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
        ],
        "support_terms": [
            "new energy",
            "green energy",
            "production capacity",
            "business expansion",
            "new facility",
            "market presence",
            "manufacturing facility",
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
        ],
        "support_terms": [
            "capex",
            "capital investment",
            "investment plan",
            "investment commitment",
            "funding requirement",
            "growth investment",
            "capital deployment",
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
        ],
        "minimum_support_terms": 2,
    },
}


# ---------------------------------------------------------
# 2. DOCUMENT AND PASSAGE EXCLUSION RULES
# ---------------------------------------------------------

# Pages dominated by these sections are not considered
# reliable sources for strategic-change detection.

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

# Financial statement and statutory passages are filtered
# individually so that a relevant strategic passage on
# an otherwise useful page is not automatically discarded.

EXCLUDED_SENTENCE_PATTERNS = [
    r"\baverage capital employed\b",
    r"\breturn on capital employed\b",
    r"\bdebt[- ]equity ratio\b",
    r"\bearnings per share\b",
    r"\bprofit before tax\b",
    r"\bstatement of profit and loss\b",
    r"\bstatement of changes in equity\b",
    r"\bnotes forming part of",
    r"\n?notes to the financial statements",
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

# These phrases indicate potentially useful narrative
# sections. Their presence adds context, but does not
# independently qualify a passage.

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
# 3. TEXT NORMALIZATION AND MATCHING
# ---------------------------------------------------------

def normalize_text(text):
    """Normalize whitespace without changing source wording."""
    return re.sub(r"\s+", " ", text or "").strip()


def find_term_matches(text, terms):
    """Return distinct terms found using case-insensitive matching."""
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
    """
    Split extracted PDF text into approximate sentences.

    This is intentionally conservative. It avoids adding
    unrelated adjacent sentences to the evidence excerpt.
    """
    text = normalize_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?])\s+(?=[A-Z0-9])",
        text
    )

    return [
        sentence.strip()
        for sentence in sentences
        if len(sentence.strip()) >= 35
    ]


def is_excluded_sentence(sentence):
    """Check whether a passage is primarily financial or statutory."""
    for pattern in EXCLUDED_SENTENCE_PATTERNS:
        if re.search(pattern, sentence, re.IGNORECASE):
            return True

    return False


def is_excluded_page(text):
    """Identify pages dominated by auditor-report content."""
    lower_text = text.lower()

    matches = sum(
        1
        for pattern in EXCLUDED_PAGE_PATTERNS
        if re.search(pattern, lower_text)
    )

    # A single generic reference to an auditor is not enough.
    # Multiple auditor-report indicators make exclusion stronger.
    return matches >= 2


def calculate_contents_penalty(text):
    """Penalize likely contents and navigation pages."""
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
    """Check for a potentially relevant narrative section."""
    lower_text = text.lower()

    return any(
        indicator in lower_text
        for indicator in STRATEGIC_SECTION_INDICATORS
    )


# ---------------------------------------------------------
# 4. CATEGORY-SPECIFIC PASSAGE QUALIFICATION
# ---------------------------------------------------------

def evaluate_sentence(sentence, category, rules):
    """
    Evaluate one passage.

    A passage must contain an action indicator and either:
    - At least one category-specific strong term, or
    - The required number of supporting terms.
    """
    if is_excluded_sentence(sentence):
        return None

    strong_matches = find_term_matches(
        sentence,
        rules["strong_terms"]
    )

    support_matches = find_term_matches(
        sentence,
        rules["support_terms"]
    )

    action_matches = find_term_matches(
        sentence,
        rules["action_terms"]
    )

    enough_topic_context = (
        bool(strong_matches)
        or len(support_matches) >= rules["minimum_support_terms"]
    )

    if not enough_topic_context or not action_matches:
        return None

    score = (
        len(strong_matches) * 3
        + len(support_matches)
        + len(action_matches) * 2
    )

    return {
        "sentence": sentence,
        "strong_matches": strong_matches,
        "support_matches": support_matches,
        "action_matches": action_matches,
        "score": score,
    }


def extract_contextual_excerpts(
    qualified_passages
):
    """
    Return the strongest qualifying passages.

    Only qualifying sentences are used. Unrelated adjacent
    sentences are deliberately not appended.
    """
    ordered = sorted(
        qualified_passages,
        key=lambda item: item["score"],
        reverse=True
    )

    selected = []
    seen = set()

    for item in ordered:
        excerpt = normalize_text(item["sentence"])

        if not excerpt:
            continue

        if len(excerpt) > MAX_EXCERPT_CHARACTERS:
            excerpt = excerpt[:MAX_EXCERPT_CHARACTERS].rsplit(
                " ",
                1
            )[0] + "..."

        key = excerpt.lower()

        if key in seen:
            continue

        seen.add(key)
        selected.append(excerpt)

        if len(selected) >= MAX_EXCERPTS_PER_PAGE:
            break

    return selected


def evaluate_page_relevance(page, category, rules):
    """Evaluate one document page for one strategic category."""
    text = normalize_text(
        page.get("page_text", "")
    )

    if len(text) < MIN_PAGE_CHARACTERS:
        return None

    if is_excluded_page(text):
        return None

    contents_penalty = calculate_contents_penalty(text)

    # Contents-heavy pages are not reliable evidence sources.
    if contents_penalty >= 4:
        return None

    sentences = split_into_sentences(text)

    qualified_passages = []

    for sentence in sentences:
        result = evaluate_sentence(
            sentence,
            category,
            rules
        )

        if result:
            qualified_passages.append(result)

    if not qualified_passages:
        return None

    strong_matches = list(dict.fromkeys(
        term
        for item in qualified_passages
        for term in item["strong_matches"]
    ))

    support_matches = list(dict.fromkeys(
        term
        for item in qualified_passages
        for term in item["support_matches"]
    ))

    action_matches = list(dict.fromkeys(
        term
        for item in qualified_passages
        for term in item["action_matches"]
    ))

    raw_score = sum(
        item["score"]
        for item in qualified_passages
    )

    section_context = has_strategic_section_context(text)

    if section_context:
        raw_score += 1

    relevance_score = max(
        0,
        raw_score - contents_penalty
    )

    if relevance_score < MIN_RELEVANCE_SCORE:
        return None

    excerpts = extract_contextual_excerpts(
        qualified_passages
    )

    if not excerpts:
        return None

    # A high-strength page requires stronger topic evidence.
    evidence_strength = (
        "high"
        if (
            relevance_score >= 8
            and bool(strong_matches)
            and bool(action_matches)
        )
        else "moderate"
    )

    return {
        "category": category,
        "company_symbol": page.get("company_symbol"),
        "document_sha256": page.get("document_sha256"),
        "document_url": page.get("document_url"),
        "pdf_page_number": page.get("page_number"),
        "page_number_convention": "1-based",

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

        "qualified_passage_count": len(
            qualified_passages
        ),

        "source_excerpts": excerpts,

        "extraction_engine": page.get("extraction_engine"),
        "evidence_method": "qualified_action_oriented_passages_v1.2",
    }


def get_page_evidence(page, category, rules):
    """Compatibility wrapper for page-level evidence evaluation."""
    return evaluate_page_relevance(
        page,
        category,
        rules
    )


# ---------------------------------------------------------
# 5. ANNUAL REPORT LOADING AND VALIDATION
# ---------------------------------------------------------

def load_annual_reports(db):
    """Load extracted annual reports in chronological order."""
    reports = list(
        db.filings.find({
            "company_symbol": COMPANY_SYMBOL,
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


def load_document_pages(db, report):
    """Load and validate every stored page for an annual report."""
    doc_hash = report.get("sha256")

    pages = list(
        db.document_pages.find({
            "company_symbol": COMPANY_SYMBOL,
            "document_sha256": doc_hash,
        }).sort("page_number", 1)
    )

    expected_pages = report.get("page_count")

    if not pages:
        raise ValueError(
            f"No stored pages found for "
            f"{report.get('financial_year')}."
        )

    if expected_pages and len(pages) != expected_pages:
        raise ValueError(
            f"Page count mismatch for "
            f"{report.get('financial_year')}: "
            f"expected {expected_pages}, found {len(pages)}."
        )

    actual_page_numbers = [
        page.get("page_number")
        for page in pages
    ]

    expected_page_numbers = list(
        range(1, len(pages) + 1)
    )

    if actual_page_numbers != expected_page_numbers:
        raise ValueError(
            f"Unexpected page numbering in "
            f"{report.get('financial_year')}."
        )

    return pages


# ---------------------------------------------------------
# 6. REPORT ANALYSIS
# ---------------------------------------------------------

def analyze_report_pages(pages):
    """Evaluate every page against every strategic category."""
    category_evidence = {
        category: []
        for category in STRATEGIC_CATEGORIES
    }

    for page in pages:
        for category, rules in STRATEGIC_CATEGORIES.items():
            evidence = get_page_evidence(
                page,
                category,
                rules
            )

            if evidence:
                category_evidence[category].append(
                    evidence
                )

    return category_evidence


def select_representative_evidence(evidence):
    """Select the strongest evidence pages."""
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
    Calculate an aggregate evidence level.

    High:
      - At least two high-strength pages, OR
      - One high-strength page with at least two strong terms.

    Moderate:
      - At least one qualifying page, but not enough for high.

    None:
      - No qualifying evidence pages.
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
# 7. CONSERVATIVE CHANGE CLASSIFICATION
# ---------------------------------------------------------

def classify_change(previous_evidence, current_evidence):
    """
    Classify changes using aggregate evidence strength.

    A single moderate page cannot establish a newly observed
    strategic theme.
    """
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
            "Some relevant passages were detected in the newer "
            "report, but the evidence is not strong enough to "
            "classify the theme as newly observed."
        )

    if current_level != "none" and previous_level != "none":
        return (
            "recurring_theme_candidate",
            "Qualified evidence was detected in both reporting "
            "periods. This indicates recurring evidence of the "
            "topic, not necessarily an unchanged strategic "
            "commitment."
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
        "No passages met the current evidence qualification "
        "criteria in either report. This is not proof that the "
        "topic is absent from the company's strategy."
    )


def build_comparison_findings(
    previous_report,
    current_report,
    previous_analysis,
    current_analysis
):
    """Build evidence-backed findings for all strategic categories."""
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
# 8. REPORT GENERATION
# ---------------------------------------------------------

def build_report(
    previous_report,
    current_report,
    previous_analysis,
    current_analysis
):
    """Build one MongoDB-ready comparison report."""
    findings = build_comparison_findings(
        previous_report,
        current_report,
        previous_analysis,
        current_analysis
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
        "company_symbol": COMPANY_SYMBOL,

        "comparison_period": (
            f"{previous_year} vs {current_year}"
        ),

        "previous_period": previous_year,
        "current_period": current_year,

        "analysis_method": (
            "qualified_action_oriented_passages_v1.2"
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

        "summary": {
            "total_categories": len(findings),
            "classification_counts": classification_counts,
            "review_required_count": len(findings),
        },

        "findings": findings,

        "limitations": [
            "The analysis is deterministic and keyword-based.",
            "Action-oriented passage qualification reduces but does "
            "not eliminate false positives.",
            "A recurring theme does not prove unchanged strategic "
            "commitment.",
            "A newly observed theme candidate does not prove a new "
            "corporate initiative.",
            "Sentence extraction may be imperfect when PDF text "
            "layout is complex.",
            "Section detection uses text indicators rather than "
            "a complete document-layout model.",
            "A missing match does not prove that an initiative was "
            "discontinued.",
            "The system does not yet perform semantic interpretation.",
            "PDF page numbers are 1-based document page positions, "
            "not printed page numbers.",
            "The current implementation covers Reliance annual "
            "reports only.",
        ],

        "generated_at": datetime.now(timezone.utc),
    }


# ---------------------------------------------------------
# 9. MONGODB PERSISTENCE
# ---------------------------------------------------------

def save_report(db, report):
    """
    Upsert by report version and comparison period.

    v1.2.0 creates separate records from v1.0.0 and v1.1.0.
    Previous reports remain preserved.
    """
    query = {
        "report_type": REPORT_TYPE,
        "analysis_version": ANALYSIS_VERSION,
        "company_symbol": COMPANY_SYMBOL,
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
# 10. MAIN EXECUTION
# ---------------------------------------------------------

def run_strategic_change_tracker():
    """Run the complete strategic change detection pipeline."""
    client, db = connect_to_mongodb()

    try:
        print("\n========== STRATEGIC CHANGE TRACKER ==========")
        print("Company:", COMPANY_SYMBOL)
        print("Analysis version:", ANALYSIS_VERSION)
        print("Method: Qualified action-oriented passages")

        reports = load_annual_reports(db)

        print("\nAnnual reports found:", len(reports))

        analyzed_reports = []

        for report in reports:
            year = report.get("financial_year")

            print(f"\nLoading {year}...")

            pages = load_document_pages(
                db,
                report
            )

            print("Verified pages:", len(pages))

            analysis = analyze_report_pages(pages)

            for category, evidence in analysis.items():
                strength = summarize_evidence_strength(
                    evidence
                )

                print(
                    f"  {category}: "
                    f"{len(evidence)} candidate pages | "
                    f"strength: {strength['evidence_level']} | "
                    f"high-strength pages: "
                    f"{strength['high_strength_page_count']}"
                )

            analyzed_reports.append({
                "report": report,
                "analysis": analysis,
            })

        print("\n========== GENERATING COMPARISONS ==========")

        saved_count = 0

        for index in range(1, len(analyzed_reports)):
            previous = analyzed_reports[index - 1]
            current = analyzed_reports[index]

            report = build_report(
                previous["report"],
                current["report"],
                previous["analysis"],
                current["analysis"],
            )

            result = save_report(
                db,
                report
            )

            saved_count += 1

            print("\n----------------------------------------")
            print(
                "Comparison:",
                report["comparison_period"]
            )

            print(
                "Categories analyzed:",
                report["summary"]["total_categories"]
            )

            print("Classification counts:")

            for classification, count in (
                report["summary"]["classification_counts"].items()
            ):
                print(f"  {classification}: {count}")

            print("MongoDB operation:")
            print(
                "  Inserted:",
                result.upserted_id is not None
            )
            print(
                "  Modified:",
                result.modified_count
            )

        print("\n========== EXECUTION SUMMARY ==========")
        print("Annual reports analyzed:", len(analyzed_reports))
        print("Comparisons saved:", saved_count)
        print("Report type:", REPORT_TYPE)
        print("Analysis version:", ANALYSIS_VERSION)
        print("Execution completed successfully.")

    finally:
        client.close()


if __name__ == "__main__":
    run_strategic_change_tracker()
