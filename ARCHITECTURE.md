# Architecture
```
NSE CSV -> companies | NSE announcements API / manifest.csv -> documents(state machine)
 -> download(retry, sha256 dedupe) -> pdfplumber per page (process pool; needs_ocr flag)
 -> pages + FTS5 index -> intel (regex/keyword facts w/ doc+page) -> research (FTS5 retrieval, insufficient-evidence rule) -> Flask UI
```
SQLite single file (simple, resumable). States: discovered→downloaded→processed|partial|extract_failed; failed; duplicate.
Conventional code is used wherever deterministic (parsing, dedupe); AI is optional and not required for the core run.
