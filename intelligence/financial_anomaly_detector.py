"""Backward-compatible entry point for generalized anomaly screening.

The detector consumes the generalized financial performance reports for the
57-company project cohort. Signals remain deterministic screening indicators.
"""
from intelligence.generalized_financial_anomaly_detector import (
    build_anomaly_report,
    generate_project_anomaly_reports,
    persist_anomaly_report,
)

def main():
    generate_project_anomaly_reports()


if __name__ == "__main__":
    main()
