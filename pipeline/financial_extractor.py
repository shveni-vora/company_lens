"""Backward-compatible entry point for generalized financial extraction.

The former Reliance-only coordinate/page configuration is retired. Use the
cohort-aware, evidence-first PDF-text candidate extractor instead.
"""
from pipeline.generalized_financial_extractor import (
    build_candidates,
    main,
    parse_candidate_page,
    persist_candidates,
)

if __name__ == "__main__":
    main()
