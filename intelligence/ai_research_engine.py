
import re
from datetime import datetime, timezone

from database.mongodb import connect_to_mongodb
from intelligence.ai_provider import create_ai_provider

from intelligence.session_followup_memory import (
    add_user_question,
    add_research_response,
    resolve_company_context,
    get_session_context,
)


RESEARCH_VERSION = "1.3.0"
AI_ORCHESTRATION_VERSION = "1.0.0"
SESSION_INTEGRATION_VERSION = "1.0.0"


# ============================================================
# 1. NATURAL LANGUAGE TO FINANCIAL METRIC MAPPING
# ============================================================

METRIC_KEYWORDS = {
    "revenue_from_operations": [
        "revenue", "sales", "turnover", "revenue from operations"
    ],
    "profit_after_tax": [
        "profit after tax", "pat", "net profit"
    ],
    "total_expenses": [
        "expenses", "total expenses", "costs"
    ],
    "other_income": [
        "other income"
    ],
    "basic_eps": [
        "basic eps", "eps", "earnings per share"
    ],
    "diluted_eps": [
        "diluted eps"
    ],
    "total_income": [
        "total income"
    ],
    "profit_before_share_of_associates_and_tax": [
        "profit before tax", "pbt"
    ],
    "profit_for_the_year": [
        "profit for the year"
    ],
    "profit_attributable_to_owners": [
        "profit attributable to owners", "owners' profit"
    ],
    "profit_attributable_to_nci": [
        "profit attributable to nci", "non controlling interests"
    ],
    "share_of_profit_of_associates_and_jvs": [
        "share of profit of associates", "joint venture profit"
    ],
}


# ============================================================
# 2. STRATEGIC AND ANOMALY KEYWORDS
# ============================================================

STRATEGIC_KEYWORDS = {
    "business_expansion": [
        "expansion", "capacity", "new business",
        "growth project", "business expansion"
    ],
    "capital_allocation": [
        "capital allocation", "capital expenditure",
        "capex", "investment"
    ],
    "strategic_priorities": [
        "strategic priorities", "priorities", "strategy"
    ],
    "technology_innovation": [
        "technology", "innovation",
        "artificial intelligence", "ai", "digital"
    ],
    "partnerships_acquisitions": [
        "partnership", "acquisition",
        "joint venture", "merger"
    ],
    "sustainability": [
        "sustainability", "net zero",
        "decarbonisation", "decarbonization",
        "renewable energy", "emissions"
    ],
    "management_outlook": [
        "management outlook", "outlook",
        "future plans", "forward looking"
    ],
}


ANOMALY_KEYWORDS = [
    "anomaly", "anomalies", "risk", "risks",
    "unusual", "warning", "warnings",
    "red flag", "red flags", "concern", "concerns",
    "exception", "exceptions",
    "financial irregularity", "financial irregularities"
]


# ============================================================
# 3. TEXT NORMALIZATION AND TOPIC IDENTIFICATION
# ============================================================

def normalize_text(value):
    return re.sub(
        r"\s+",
        " ",
        str(value or "").strip().lower()
    )


def contains_keyword(text, keyword):
    pattern = (
        r"(?<!\w)"
        + re.escape(keyword)
        + r"(?!\w)"
    )

    return re.search(pattern, text) is not None


def identify_company(question, companies):
    normalized_question = normalize_text(question)

    for company in companies:
        symbol = normalize_text(company.get("symbol"))

        name = normalize_text(
            company.get("company_name")
            or company.get("name")
        )

        if symbol and contains_keyword(
            normalized_question, symbol
        ):
            return company

        if name and name in normalized_question:
            return company

    return None


def identify_metrics(question):
    normalized_question = normalize_text(question)
    selected_metrics = []

    for metric, keywords in METRIC_KEYWORDS.items():
        if any(
            contains_keyword(normalized_question, keyword)
            for keyword in keywords
        ):
            selected_metrics.append(metric)

    return selected_metrics


def identify_strategic_categories(question):
    normalized_question = normalize_text(question)
    selected_categories = []

    for category, keywords in STRATEGIC_KEYWORDS.items():
        if any(
            contains_keyword(normalized_question, keyword)
            for keyword in keywords
        ):
            selected_categories.append(category)

    return selected_categories


def identify_research_topics(question):
    normalized_question = normalize_text(question)

    metrics = identify_metrics(question)
    strategic = identify_strategic_categories(question)

    anomaly_requested = any(
        contains_keyword(normalized_question, keyword)
        for keyword in ANOMALY_KEYWORDS
    )

    general_research = not (
        metrics or strategic or anomaly_requested
    )

    return {
        "metrics": metrics,
        "strategic_categories": strategic,
        "anomalies": anomaly_requested,
        "general_research": general_research,
    }


# ============================================================
# 4. FINANCIAL EVIDENCE RETRIEVAL
# ============================================================

def retrieve_financial_evidence(db, symbol, metrics):
    query = {
        "company_symbol": symbol,
        "validation_status": "validated",
        "consolidation": "consolidated",
    }

    if metrics:
        query["metric"] = {"$in": metrics}

    records = list(
        db["financial_data"].find(query).sort(
            [("metric", 1), ("period_label", -1)]
        )
    )

    evidence = []

    for record in records:
        evidence.append({
            "evidence_type": "financial_metric",
            "company_symbol": symbol,
            "metric": record.get("metric"),
            "value": record.get("metric_value"),
            "unit": record.get("unit"),
            "period": record.get("period_label"),
            "consolidation": record.get("consolidation"),
            "validation_status": record.get(
                "validation_status"
            ),
            "source_url": record.get("document_url"),
            "document_sha256": record.get(
                "document_sha256"
            ),
            "pdf_page_index": record.get("page_number"),
            "printed_page_number": record.get(
                "printed_page_number"
            ),
            "page_number_convention": (
                "zero-based PDF page index"
            ),
            "source_excerpt": record.get("source_excerpt"),
        })

    return evidence


# ============================================================
# 5. STRATEGIC EVIDENCE RETRIEVAL
# ============================================================

def retrieve_strategic_evidence(db, symbol, categories):
    reports = list(
        db["intelligence_reports"].find({
            "report_type": "strategic_change_tracker",
            "report_status": "completed",
            "analysis_version": "1.3.0",
            "company_symbol": symbol,
        })
    )

    evidence = []

    for report in reports:
        for finding in report.get("findings", []):
            category = finding.get("category")

            if categories and category not in categories:
                continue

            for period_key in [
                "previous_evidence",
                "current_evidence",
            ]:
                for item in finding.get(period_key, []):
                    evidence.append({
                        "evidence_type": "strategic_evidence",
                        "company_symbol": symbol,
                        "category": category,
                        "evidence_period": period_key,
                        "financial_year": item.get(
                            "financial_year"
                        ),
                        "evidence_strength": item.get(
                            "evidence_strength"
                        ),
                        "matched_terms": item.get(
                            "matched_terms", []
                        ),
                        "source_excerpts": item.get(
                            "source_excerpts", []
                        ),
                        "source_url": item.get("document_url"),
                        "document_sha256": item.get(
                            "document_sha256"
                        ),
                        "pdf_page_number": item.get(
                            "pdf_page_number"
                        ),
                        "page_number_convention": item.get(
                            "page_number_convention"
                        ),
                        "classification": finding.get(
                            "classification"
                        ),
                        "comparison_period": report.get(
                            "comparison_period"
                        ),
                    })

    return evidence


# ============================================================
# 6. FINANCIAL ANOMALY RETRIEVAL
# ============================================================

def retrieve_anomaly_evidence(db, symbol):
    reports = list(
        db["intelligence_reports"].find({
            "report_type": "financial_anomaly_detection",
            "company_symbol": symbol,
        })
    )

    evidence = []

    for report in reports:
        for finding in report.get("findings", []):
            supporting_evidence = []

            for item in finding.get("evidence", []):
                supporting_evidence.append({
                    "metric": item.get("metric"),
                    "period": item.get("period"),
                    "value": item.get("value"),
                    "unit": item.get("unit"),
                    "source_url": item.get("source_url"),
                    "document_sha256": item.get(
                        "document_sha256"
                    ),
                    "pdf_page_index": item.get(
                        "pdf_page_index"
                    ),
                    "printed_page_number": item.get(
                        "printed_page_number"
                    ),
                    "source_excerpt": item.get(
                        "source_excerpt"
                    ),
                    "validation_status": item.get(
                        "validation_status"
                    ),
                })

            evidence.append({
                "evidence_type": "financial_anomaly",
                "company_symbol": symbol,
                "finding_id": finding.get("finding_id"),
                "category": finding.get("category"),
                "severity": finding.get("severity"),
                "title": finding.get("title"),
                "observation": finding.get("observation"),
                "interpretation": finding.get(
                    "interpretation"
                ),
                "status": finding.get("status"),
                "metrics": finding.get("metrics", []),
                "indicator_values": finding.get(
                    "indicator_values", {}
                ),
                "evidence": supporting_evidence,
                "detection_method": finding.get(
                    "detection_method"
                ),
            })

    return evidence


# ============================================================
# 7. SOURCE REFERENCE FORMATTING
# ============================================================

def format_source_reference(item, page_index_key="pdf_page_index"):
    references = []

    page_index = item.get(page_index_key)
    printed_page = item.get("printed_page_number")
    source_url = item.get("source_url")

    if page_index is not None:
        references.append(
            f"PDF page index (zero-based): {page_index}"
        )

    if printed_page is not None:
        references.append(
            f"Printed page: {printed_page}"
        )

    if source_url:
        references.append(f"Source URL: {source_url}")

    if item.get("document_sha256"):
        references.append(
            f"Document SHA256: {item['document_sha256']}"
        )

    if not references:
        return "Source reference unavailable."

    return " | ".join(references)


# ============================================================
# 8. ANSWER FORMATTING
# ============================================================

def format_financial_answer(financial):
    lines = []

    if not financial:
        return [
            "No validated financial records were found "
            "for the requested metrics."
        ]

    for item in financial:
        lines.append(
            f"- {item.get('metric')}: "
            f"{item.get('value')} "
            f"{item.get('unit') or ''} "
            f"({item.get('period') or 'Period unavailable'})."
        )

        lines.append(
            "  " + format_source_reference(item)
        )

        excerpt = item.get("source_excerpt")

        if excerpt:
            lines.append(
                f"  Source excerpt: {excerpt}"
            )

    return lines


def format_strategic_answer(strategic):
    lines = []

    if not strategic:
        return [
            "No matching strategic evidence was retrieved."
        ]

    for item in strategic:
        lines.append(
            f"- Category: {item.get('category')}; "
            f"financial year: "
            f"{item.get('financial_year') or 'Not specified'}; "
            f"classification: "
            f"{item.get('classification') or 'Not specified'}; "
            f"evidence strength: "
            f"{item.get('evidence_strength') or 'Not specified'}."
        )

        lines.append(
            "  " + format_source_reference(
                item,
                page_index_key="pdf_page_number"
            )
        )

        for excerpt in item.get("source_excerpts", []):
            lines.append(
                f"  Source excerpt: {excerpt}"
            )

    return lines


def format_anomaly_answer(anomalies):
    lines = []

    if not anomalies:
        return [
            "No stored anomaly findings were retrieved. "
            "This does not prove that no financial risks exist."
        ]

    for item in anomalies:
        lines.append(
            f"- {item.get('title') or item.get('finding_id')}"
        )

        lines.append(
            f"  Severity: {item.get('severity') or 'Unspecified'}"
        )

        lines.append(
            f"  Observation: "
            f"{item.get('observation') or 'Not available'}"
        )

        lines.append(
            f"  Interpretation: "
            f"{item.get('interpretation') or 'Not available'}"
        )

        lines.append(
            f"  Review status: "
            f"{item.get('status') or 'Not available'}"
        )

        for source in item.get("evidence", []):
            lines.append(
                f"  Supporting metric: "
                f"{source.get('metric')} "
                f"({source.get('period')})"
            )

            lines.append(
                "    " + format_source_reference(source)
            )

            excerpt = source.get("source_excerpt")

            if excerpt:
                lines.append(
                    f"    Source excerpt: {excerpt}"
                )

    return lines


# ============================================================
# 9. FINAL EVIDENCE-BASED ANSWER BUILDER
# ============================================================

def build_answer(
    symbol,
    topics,
    financial,
    strategic,
    anomalies,
):
    sections = [
        f"RESEARCH RESULTS FOR {symbol}"
    ]

    if topics["metrics"]:
        sections.append("\nFINANCIAL EVIDENCE")
        sections.extend(
            format_financial_answer(financial)
        )

    if (
        topics["strategic_categories"]
        or topics["general_research"]
    ):
        sections.append("\nSTRATEGIC EVIDENCE")
        sections.extend(
            format_strategic_answer(strategic)
        )

    if topics["anomalies"] or topics["general_research"]:
        sections.append("\nFINANCIAL ANOMALY EVIDENCE")
        sections.extend(
            format_anomaly_answer(anomalies)
        )

    sections.append(
        "\nEVIDENCE LIMITATIONS\n"
        "- Results reflect only documents processed by Company Lens.\n"
        "- Missing evidence does not prove that an activity or risk "
        "does not exist.\n"
        "- Financial figures are retrieved from validated "
        "consolidated records.\n"
        "- Anomaly findings are deterministic research signals, "
        "not proof of misconduct.\n"
        "- Strategic evidence inherits the limitations of "
        "Strategic Change Tracker v1.3.0.\n"
        "- PDF page indices are zero-based and differ from "
        "printed page numbers."
    )

    return "\n".join(sections)


# ============================================================
# 10. OFFLINE AI ORCHESTRATION
# ============================================================

def run_ai_orchestration(
    question,
    symbol,
    topics,
    financial,
    strategic,
    anomalies,
):
    """
    Run the offline mock provider.

    Mock output is diagnostic only. It never generates
    or modifies factual research conclusions.
    """

    system_prompt = (
        "You are the Company Lens research orchestration layer. "
        "Never invent financial facts, strategic findings, "
        "anomalies, citations, or source references. "
        "Only verified evidence may support factual conclusions. "
        "Missing evidence must be described as unavailable, "
        "not as proof that something does not exist."
    )

    user_prompt = (
        f"Research question: {question}\n"
        f"Company symbol: {symbol}\n"
        f"Identified topics: {topics}\n"
        "Verify the orchestration request and acknowledge "
        "the supplied evidence counts. Do not create "
        "business conclusions."
    )

    context = {
        "company_symbol": symbol,
        "research_question": question,
        "identified_topics": topics,
        "evidence_counts": {
            "financial": len(financial),
            "strategic": len(strategic),
            "anomalies": len(anomalies),
            "total": (
                len(financial)
                + len(strategic)
                + len(anomalies)
            ),
        },
        "research_version": RESEARCH_VERSION,
        "orchestration_version": AI_ORCHESTRATION_VERSION,
    }

    provider = create_ai_provider(provider="mock")

    response = provider.generate(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        context=context,
    )

    return {
        "provider": response.provider,
        "model": response.model,
        "status": response.status,
        "is_mock": response.is_mock,
        "generated_at": response.generated_at,
        "input_fingerprint": response.input_fingerprint,
        "metadata": response.metadata,
        "output": response.output_text,
        "orchestration_version": AI_ORCHESTRATION_VERSION,
        "used_for_factual_answer": False,
    }


# ============================================================
# 11. RESEARCH RECORD PERSISTENCE
# ============================================================

def persist_research_record(db, research_record):
    """Persist the completed research record in MongoDB."""

    result = db["research_queries"].insert_one(
        research_record
    )

    return result.inserted_id


def persist_research_record_safely(db, research_record):
    """Return persistence outcome without discarding an already-built answer."""
    try:
        return persist_research_record(db, research_record), None
    except Exception as error:
        return None, f"{type(error).__name__}: {error}"


# ============================================================
# 12. SESSION CONTEXT RESOLUTION
# ============================================================

def resolve_research_company(
    question,
    companies,
    session_id=None,
):
    """
    Resolve the company for a research question.

    Priority:
    1. Company explicitly identified in the current question.
    2. Company remembered in the supplied session.
    3. Ask for a company if neither is available.

    Returns:
        company document or None
        resolution metadata
    """

    explicit_company = identify_company(
        question,
        companies
    )

    if explicit_company:
        return explicit_company, {
            "resolved": True,
            "resolution_source": "explicit_current_question",
            "company_symbol": explicit_company.get("symbol"),
        }

    if not session_id:
        return None, {
            "resolved": False,
            "resolution_source": "unresolved",
            "company_symbol": None,
        }

    try:
        memory_resolution = resolve_company_context(
            session_id=session_id
        )
    except Exception as error:
        # Session storage is optional context. A missing or temporarily
        # unwritable session must not prevent an explicitly company-scoped
        # research request from being answered.
        return None, {
            "resolved": False,
            "resolution_source": "session_unavailable",
            "company_symbol": None,
            "session_error": f"{type(error).__name__}: {error}",
        }

    if not memory_resolution.get("resolved"):
        return None, memory_resolution

    symbol = memory_resolution.get("company_symbol")

    company = next(
        (
            item for item in companies
            if item.get("symbol") == symbol
        ),
        None
    )

    if not company:
        raise ValueError(
            f"Session memory refers to company '{symbol}', "
            "but that company is not present in the "
            "registered companies collection."
        )

    return company, memory_resolution


# ============================================================
# 13. SESSION QUESTION AND RESEARCH LINKING
# ============================================================

def record_session_question(
    session_id,
    question,
    company,
    topics,
):
    """
    Store the question in session memory.

    When the company was inherited from memory, no new
    explicit company is supplied. Existing context remains.
    """

    if not session_id:
        return None

    explicit_company_symbol = None
    explicit_company_name = None

    if company:
        # The caller determines whether this question explicitly
        # named the company. This function receives the company
        # document only for a successfully resolved question.
        explicit_company_symbol = company.get("symbol")
        explicit_company_name = (
            company.get("company_name")
            or company.get("name")
        )

    return add_user_question(
        session_id=session_id,
        question=question,
        company_symbol=explicit_company_symbol,
        company_name=explicit_company_name,
        topics=(
            topics.get("metrics", [])
            + topics.get("strategic_categories", [])
            + (
                ["anomalies"]
                if topics.get("anomalies")
                else []
            )
        ),
    )


def link_research_to_session(
    session_id,
    research_record,
    research_record_id,
):
    """
    Attach the saved research record reference to session memory.
    """

    if not session_id:
        return None

    research_record["_id"] = research_record_id

    return add_research_response(
        session_id=session_id,
        research_record=research_record,
    )


# ============================================================
# 14. RESEARCH EXECUTION
# ============================================================

def run_research(question, session_id=None):

    if not question or not question.strip():
        print("Please enter a valid research question.")
        return

    question = question.strip()

    client, db = connect_to_mongodb()

    try:
        companies = list(
            db["companies"].find({})
        )

        # ----------------------------------------------------
        # Resolve company using question or session memory
        # ----------------------------------------------------

        company, resolution = resolve_research_company(
            question=question,
            companies=companies,
            session_id=session_id,
        )

        topics = identify_research_topics(question)

        # ----------------------------------------------------
        # Load session context and store the new question
        # ----------------------------------------------------

        session_context = None
        session_memory_error = None

        if session_id:
            try:
                session_context = get_session_context(
                    session_id=session_id
                )
            except Exception as error:
                session_memory_error = (
                    f"{type(error).__name__}: {error}"
                )

            try:
                if not company:
                    # Preserve the unresolved question when session storage
                    # is available, without inventing a company.
                    add_user_question(
                        session_id=session_id,
                        question=question,
                        topics=(
                            topics.get("metrics", [])
                            + topics.get("strategic_categories", [])
                        ),
                    )
                else:
                    # Only update company context when the current question
                    # explicitly names a company.
                    explicitly_named = identify_company(
                        question,
                        companies
                    )

                    add_user_question(
                        session_id=session_id,
                        question=question,
                        company_symbol=(
                            explicitly_named.get("symbol")
                            if explicitly_named
                            else None
                        ),
                        company_name=(
                            explicitly_named.get("company_name")
                            or explicitly_named.get("name")
                            if explicitly_named
                            else None
                        ),
                        topics=(
                            topics.get("metrics", [])
                            + topics.get("strategic_categories", [])
                            + (
                                ["anomalies"]
                                if topics.get("anomalies")
                                else []
                            )
                        ),
                    )
            except Exception as error:
                session_memory_error = session_memory_error or (
                    f"{type(error).__name__}: {error}"
                )

        # ----------------------------------------------------
        # Company not identified
        # ----------------------------------------------------

        if not company:

            answer = (
                "I could not identify a registered company "
                "from this question or the current session. "
                "Please include the company name or ticker "
                "symbol to continue."
            )

            research_record = {
                "question": question,
                "company_symbol": None,
                "research_version": RESEARCH_VERSION,
                "research_method": "evidence_first_retrieval",
                "topics": topics,
                "session_id": session_id,
                "session_resolution": resolution,
                "session_integration_version": (
                    SESSION_INTEGRATION_VERSION
                    if session_id
                    else None
                ),
                "ai_orchestration": {
                    "status": "not_run",
                    "reason": "company_not_identified",
                },
                "answer": answer,
                "evidence": [],
                "evidence_count": 0,
                "status": "company_not_identified",
                "created_at": datetime.now(timezone.utc),
            }

            record_id = None
            persistence_error = None
            try:
                record_id = persist_research_record(db, research_record)
            except Exception as error:
                persistence_error = f"{type(error).__name__}: {error}"
                print("\nResearch answer was generated but could not be saved:", persistence_error)

            if session_id and record_id is not None:
                try:
                    link_research_to_session(
                        session_id,
                        research_record,
                        record_id,
                    )
                except Exception as error:
                    persistence_error = persistence_error or (
                        f"Session link failed: {type(error).__name__}: {error}"
                    )

            print("\n" + answer)
            if record_id is not None:
                print("\nResearch record ID:", record_id)
            else:
                print("\nResearch persistence: NOT SAVED")

            if session_id:
                print("Session ID:", session_id)

            return {
                **research_record,
                "record_id": str(record_id) if record_id is not None else None,
                "persistence_status": "saved" if record_id is not None else "not_saved",
                "persistence_error": persistence_error,
            }

        symbol = company.get("symbol")

        print("\nIdentified company:", symbol)
        print("Identified topics:", topics)

        if session_id:
            print("Session ID:", session_id)
            print(
                "Company resolution:",
                resolution.get("resolution_source")
            )

        # ----------------------------------------------------
        # Retrieve financial evidence
        # ----------------------------------------------------

        financial = []

        if topics["metrics"] or topics["general_research"]:
            financial = retrieve_financial_evidence(
                db,
                symbol,
                topics["metrics"]
            )

        # ----------------------------------------------------
        # Retrieve strategic evidence
        # ----------------------------------------------------

        strategic = []

        if (
            topics["strategic_categories"]
            or topics["general_research"]
        ):
            strategic = retrieve_strategic_evidence(
                db,
                symbol,
                topics["strategic_categories"]
            )

        # ----------------------------------------------------
        # Retrieve financial anomaly evidence
        # ----------------------------------------------------

        anomalies = []

        if topics["anomalies"] or topics["general_research"]:
            anomalies = retrieve_anomaly_evidence(
                db,
                symbol
            )

        # ----------------------------------------------------
        # Build factual answer using evidence
        # ----------------------------------------------------

        answer = build_answer(
            symbol,
            topics,
            financial,
            strategic,
            anomalies
        )

        all_evidence = (
            financial + strategic + anomalies
        )

        status = (
            "evidence_retrieved"
            if all_evidence
            else "insufficient_evidence"
        )

        # ----------------------------------------------------
        # Run offline AI orchestration
        # ----------------------------------------------------

        print("\nRunning offline AI orchestration...")

        try:
            ai_orchestration = run_ai_orchestration(
                question=question,
                symbol=symbol,
                topics=topics,
                financial=financial,
                strategic=strategic,
                anomalies=anomalies,
            )

            ai_orchestration_status = "completed"

        except Exception as error:
            ai_orchestration = {
                "status": "failed",
                "error_type": type(error).__name__,
                "error_message": str(error),
                "used_for_factual_answer": False,
            }

            ai_orchestration_status = "failed"

        # ----------------------------------------------------
        # Prepare MongoDB research record
        # ----------------------------------------------------

        research_record = {
            "question": question,
            "company_symbol": symbol,
            "company_name": (
                company.get("company_name")
                or company.get("name")
                or symbol
            ),
            "research_version": RESEARCH_VERSION,
            "research_method": "evidence_first_retrieval",
            "topics": topics,
            "answer": answer,
            "evidence": all_evidence,
            "evidence_count": len(all_evidence),
            "evidence_type_counts": {
                "financial": len(financial),
                "strategic": len(strategic),
                "anomalies": len(anomalies),
            },
            "ai_orchestration": ai_orchestration,
            "ai_orchestration_status": (
                ai_orchestration_status
            ),
            "ai_output_used_for_factual_answer": False,
            "session_id": session_id,
            "session_resolution": resolution,
            "session_integration_version": (
                SESSION_INTEGRATION_VERSION
                if session_id
                else None
            ),
            "session_context": (
                {
                    "previous_questions": (
                        session_context.get(
                            "previous_questions", []
                        )
                    ),
                    "previous_research_record_ids": (
                        session_context.get(
                            "research_record_ids", []
                        )
                    ),
                    "resolution_source": (
                        resolution.get("resolution_source")
                    ),
                }
                if session_context
                else None
            ),
            "session_memory_error": session_memory_error,
            "status": status,
            "created_at": datetime.now(timezone.utc),
        }

        # ----------------------------------------------------
        # Save research result
        # ----------------------------------------------------

        record_id, persistence_error = persist_research_record_safely(
            db, research_record
        )
        if persistence_error:
            print(
                "\nResearch answer was generated but could not be saved: "
                + persistence_error
            )

        # Session linking is best-effort and must not hide a generated answer.
        if session_id and record_id is not None:
            try:
                link_research_to_session(
                    session_id=session_id,
                    research_record=research_record,
                    research_record_id=record_id,
                )
            except Exception as error:
                persistence_error = persistence_error or (
                    f"Session link failed: {type(error).__name__}: {error}"
                )

        # ----------------------------------------------------
        # Display results
        # ----------------------------------------------------

        print("\n========== COMPANY LENS RESEARCH ==========")

        print("Company:", symbol)
        print("Research version:", RESEARCH_VERSION)
        print("Research status:", status)

        if session_id:
            print("Session integration:", SESSION_INTEGRATION_VERSION)
            print(
                "Company resolution source:",
                resolution.get("resolution_source")
            )

        print("\nEvidence counts:")
        print("Financial:", len(financial))
        print("Strategic:", len(strategic))
        print("Anomalies:", len(anomalies))
        print("Total:", len(all_evidence))

        print("\nAI orchestration:")
        print("Provider:", ai_orchestration.get("provider", "N/A"))
        print("Model:", ai_orchestration.get("model", "N/A"))
        print("Status:", ai_orchestration_status)
        print(
            "Mock mode:",
            ai_orchestration.get("is_mock", "N/A")
        )
        print(
            "AI output used for factual answer:",
            ai_orchestration.get(
                "used_for_factual_answer",
                False
            )
        )

        print("\n" + answer)

        if ai_orchestration_status == "completed":
            print("\nOffline orchestration diagnostic:")
            print(ai_orchestration["output"])

        if record_id is not None:
            print("\nResearch record ID:", record_id)
        else:
            print("\nResearch persistence: NOT SAVED")

        if session_id:
            print("Session ID:", session_id)
            if record_id is not None and persistence_error is None:
                print("Research reference linked to session memory.")

        if persistence_error:
            print("Persistence warning:", persistence_error)

        print("\n========== RESEARCH COMPLETED ==========")
        return {
            **research_record,
            "record_id": str(record_id) if record_id is not None else None,
            "persistence_status": "saved" if record_id is not None else "not_saved",
            "persistence_error": persistence_error,
        }

    finally:
        client.close()


# ============================================================
# 15. COMMAND-LINE ENTRY POINT
# ============================================================

if __name__ == "__main__":

    print("\nCOMPANY LENS — EVIDENCE-FIRST RESEARCH")
    print("Research Engine Version:", RESEARCH_VERSION)
    print("AI Orchestration Version:", AI_ORCHESTRATION_VERSION)
    print("Session Integration Version:", SESSION_INTEGRATION_VERSION)
    print("AI Mode: Offline Mock")

    session_id = input(
        "\nEnter session ID (press Enter for standalone research): "
    ).strip()

    if not session_id:
        session_id = None

    question = input(
        "\nEnter your research question: "
    ).strip()

    if question:
        run_research(
            question=question,
            session_id=session_id,
        )
    else:
        print("Please enter a valid research question.")
