# Limitations / plan
- Not yet executed by the author against live NSE/BSE: NSE API may need cookies/block bots; manifest.csv is the fallback.
- Regex financial extraction: first number on matching line; no period-column mapping, no business-segment/subsidiary/customer extraction yet. Plan: pdfplumber tables + LLM structured extraction with page citations and human check.
- No OCR (pages flagged needs_ocr). Search is keyword (FTS5), answers are extractive; no embeddings/LLM synthesis yet.
- Registry seed has 5 rows; full 100 loaded from NSE CSV or `--registry-csv`.
