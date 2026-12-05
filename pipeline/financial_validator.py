"""Backward-compatible entry point for generalized financial validation.

The former Reliance-only page and period assumptions are retired.
"""
from pipeline.generalized_financial_validator import (
    main,
    validate_company,
)

if __name__ == "__main__":
    main()
