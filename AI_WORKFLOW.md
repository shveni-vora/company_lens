# AI workflow (fill in with your real usage – evaluators score honesty)
Owner decisions: architecture, SQLite+FTS5, rule-based extraction first. Suggested agent split: scraping, processing, backend/UI, testing, review.
Template per task: prompt used → output → defect found → correction. Example prompt: "Write acquire.py that downloads PDFs from a manifest with retries and sha256 dedupe; no hardcoded credentials."
Validation: compare ≥10 extracted financial values against original PDFs and record results here (TODO: yours).
