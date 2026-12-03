# Automation
Single command: `python -m lens.pipeline`. Recovery: each step commits per document; interrupted runs resume from DB state. Failed downloads retry 3x with backoff, then are tracked in COVERAGE.json `missing_documents`. Schedule: cron `0 3 * * * cd repo && python -m lens.pipeline --discover`.
Manual: reviewing needs_ocr pages, spot-checking financial values, extending manifest if NSE blocks API access.
