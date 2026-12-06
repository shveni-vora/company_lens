# Company Lens — Intelligence Module Guide

## Final project scope

The final submission is a **57-company cohort**. The full NIFTY 100 registry remains in MongoDB, but the other 43 companies are not counted in this project's coverage, scorecard or opportunity denominator. The cohort is frozen to the first 57 symbols selected by the original alphabetically sorted batch run, ending at KOTAKBANK. Missing registry entries are reported; no substitute companies are silently added. The same project-scope helper is used by the dashboard, portfolio reports, and default batch runner.

A company may be registered in the cohort while having incomplete filings, extracted pages, financial metrics or strategic reports. Those gaps are displayed as coverage limitations; they are not converted into fabricated values or zero scores.

## Dashboard modules

### 1. Overview

Summarises the 57-company cohort, filing lifecycle, extracted page archive, research records, task ledger and recent activity. Discovery, download and extraction are separate stages. A company counts as having extracted filings only when persisted page-level records exist for at least one in-scope filing.

### 2. Company Explorer

Shows each cohort company's symbol, source industry label, broad sector classification, pipeline stages and filing history. The industry label comes from the constituent registry. The displayed broad sector is derived from the industry label when a reliable stored sector is absent; an unmapped industry is explicitly labelled rather than silently assigned to a sector.

A filing is shown as downloaded only when its per-filing status, SHA-256 metadata and local PDF path are present and the file exists. Company download completion requires every selected target filing to be downloaded or integrity-verified as an existing PDF; companies with no selected targets are labelled separately. Extracted page counts are read from persisted page records, not stale filing metadata. A completed extraction label is cross-checked against those page records.

### 3. Financial Intelligence

Uses validated, non-superseded financial records for the selected company. It displays metric count, reporting periods, consolidation basis, metric values, units, PDF page references, performance analysis, profitability indicators, deterministic business insights and source references.

The trend explorer separates different units into separate charts. This prevents values such as INR crore and INR/share from being plotted on the same axis. Consolidated and standalone records are not mixed by the generalized analysis engine.

The generalized analysis engine:
- selects the two most recent comparable periods with validated revenue and profit-after-tax values;
- compares only metrics whose units match across both periods;
- calculates margins only when numerator and revenue units match;
- excludes conflicting duplicate metric-period values rather than choosing one silently;
- retains source document hashes, URLs, excerpts, page references and validation status.

### 4. Financial Anomaly Detection

Runs deterministic screening rules against the generalized financial performance report. Signals include revenue decline, expenses growing faster than revenue, unusually fast other-income growth, profit decline despite revenue growth, net-margin deterioration, profit growth outpacing revenue and margin improvement.

Severity is a review-priority label. A HIGH or MEDIUM signal is not proof of misconduct, fraud or financial distress. A positive divergence is not a guarantee of future performance. The report depends on the metrics and periods that passed validation.

### 5. Strategic Intelligence

The Strategic Change Tracker compares annual-report evidence across reporting periods. Its categories include business expansion, capital allocation, strategic priorities, technology innovation, partnerships and acquisitions, sustainability, and management outlook.

Findings are based on keyword/context matching and source-page analysis. They are candidate observations that require human review, not a full semantic interpretation of every statement. Each available finding should retain document URL, SHA-256, PDF page reference and excerpt.

### 6. Opportunity Radar

Aggregates candidate strategic themes across the 57-company cohort. A theme is considered a cross-company candidate only when at least two distinct cohort companies have traceable evidence for it.

The priority score is a transparent heuristic used to order review work. It is not a probability, investment signal or estimate of commercial value. Themes with insufficient company coverage remain visible with that status rather than being promoted to opportunities.

### 7. Company Intelligence Scorecard

Provides one row per company in the cohort. The component weights are:
- Financial performance: 40%
- Strategic signals: 25%
- Risk signals: 20%
- Evidence quality: 15%

The overall weighted score is published only when all four component scores are available. Partial-data and insufficient-data companies remain visible without an invented overall score. Insufficient data does not mean poor performance.

### 8. Evidence Explorer

Shows validated evidence for the selected company, including metric, period, value, unit, consolidation basis, source excerpt, document hash, URL, PDF page reference and printed page when recorded.

The Evidence Graph always represents all 57 cohort companies. It adds source-document nodes from filing records, per-document extracted-page archive nodes from persisted page records, and page-reference nodes where validated financial or strategic evidence cites a specific PDF page. Financial, strategic and anomaly evidence is included only when its source and validation requirements are met. Edges represent traceable associations, not causation.

### 9. AI Research workspace

The AI Research workspace supports evidence-first question answering with the existing offline mock orchestration. Paid live-API research is not enabled. Generated answers are built from stored financial, strategic and anomaly evidence; if MongoDB cannot save a completed answer, it remains visible in the current Streamlit session with a not-saved warning. Session history still requires database persistence.

### 10. Operations Centre

Displays Agent Task Ledger states and the document-processing lifecycle. Task states include pending, running, completed and failed. Filing download and extraction states are shown separately. A missing status is not treated as completed.

## Financial extraction and validation workflow

The generalized PDF text extractor is conservative. It requires:
- an explicit two-period comparison in the page text;
- a detectable consolidated or standalone statement basis;
- a recognized unit;
- a uniquely matched metric label;
- exactly two unambiguous numeric values on the row;
- a source document hash, URL and page reference.

Candidate values are written as pending only. The generalized validator re-parses the exact source page, compares the corresponding evidence record, checks duplicate conflicts and runs accounting relationships only when all required operands share the same document, period, consolidation basis and unit. It does not infer missing values or automatically supersede records.

**Structured XBRL ingestion is not yet implemented.** The current generalized fallback is extracted PDF page text. Do not describe the current build as XBRL-enabled.

## One-command intelligence refresh

Use `python -m pipeline.run_project_intelligence` for a read-only preview. After MongoDB write access is restored, `python -m pipeline.run_project_intelligence --write` performs the ordered financial candidate, validation, performance, anomaly and research-quality steps, then refreshes the Scorecard, Opportunity Radar and Evidence Graph.

This command does not repeat filing discovery, downloads or PDF page extraction.
The slower Strategic Change Tracker is available as an explicit cohort-wide stage:

- `python -m pipeline.run_project_intelligence --include-strategic` — read-only
  preview of financial candidates plus Strategic Change Tracker processing
  for the in-scope companies.
- `python -m pipeline.run_project_intelligence --write --include-strategic`
  — persist the financial workflow and strategic comparison reports after
  MongoDB write access has been restored.
- `python -m intelligence.strategic_change_tracker --read-only` — run only
  the Strategic Change Tracker without database writes.
- `python -m intelligence.strategic_change_tracker --company ABB --read-only`
  — preview one in-scope company.

The tracker now derives the company symbol from each source filing and handles
each cohort company independently. Companies with fewer than two completed
annual reports or unavailable local PDFs are reported as insufficient/failed;
they do not stop processing of the remaining cohort. The tracker is scoped to
the frozen 57-company cohort and rejects out-of-scope symbols.

## Dashboard read-only module behavior

The dashboard can build the following portfolio reports in memory when a current
57-company report is not already stored:

- Opportunity Radar aggregates accepted, scope-tagged Strategic Change Tracker v1.4.0 reports.
- Company Intelligence Scorecard builds one status row for every registered
  cohort company and leaves unavailable component/overall scores unset.
- Evidence Explorer builds the graph from all 57 cohort companies, source
  filing records, extracted-page archive coverage, validated consolidated
  financial records, accepted strategic reports and anomaly findings.
- Financial Intelligence and Anomaly Detection can derive their current
  analysis from validated records without persisting a report.

These dashboard fallbacks are read-only. They do not create, replace, delete or
otherwise mutate MongoDB records, and they remain usable while Atlas writes are
blocked. Existing persisted reports are reused only when their analysis version
and 57-company scope are current.

Strategic Change Tracker findings are not synthesized from registry metadata.
If a company has no accepted strategic report, the workspace displays its
annual-report extraction and report coverage rather than inventing findings.
The AI Research workspace supports evidence-first retrieval and offline mock orchestration. Paid live-API research remains disabled; session-only answer retention is used when result persistence fails.

A registered cohort member is not automatically a processed company. All
portfolio reports use the frozen 57-company denominator, while scores and
findings depend on evidence that has actually been extracted and validated.

## Operational caution

The MongoDB Atlas cluster previously reached its 512 MB write quota. Existing records were preserved, but writes were blocked. Until write access is restored:
- use read-only preview commands only;
- do not run the batch pipeline;
- do not pass --write to the financial candidate extractor or validator;
- do not regenerate portfolio reports.

The read-only final audit is:

    python -m intelligence.final_project_audit

It reports the actual cohort size, per-company stage status, filing coverage, financial validation coverage, company-level report counts, portfolio report scope and Agent Task Ledger status.
