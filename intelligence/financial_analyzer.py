"""Backward-compatible entry point for generalized financial intelligence.

Analysis now operates on validated, non-superseded records for the explicit
57-company project cohort. It does not assume Reliance or fixed periods.
"""
from intelligence.generalized_financial_intelligence import (
    build_company_analysis,
    generate_company_financial_intelligence,
    generate_project_financial_intelligence,
    persist_analysis,
)

def main():
    generate_project_financial_intelligence()


if __name__ == "__main__":
    main()
