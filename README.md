# Company Lens

### Evidence-Driven Corporate Intelligence Platform

Company Lens is a corporate intelligence and financial research platform designed to transform company filings and financial disclosures into structured, traceable and actionable business insights.

It combines financial statement analysis, strategic change detection, evidence management, anomaly screening and cross-company opportunity discovery in a unified research environment.

## Core Capabilities

### 1. Company Registry and Project Cohort
- The complete NIFTY 100 registry remains preserved in MongoDB.
- The final submission scope is the defined 57-company processing cohort.
- Dashboard, company-level reports and the default batch runner use the same cohort.
- MongoDB-backed company information and metadata synchronization.

### 2. Filing Discovery and Document Processing
- Multi-company filing discovery across the final 57-company project cohort.
- NSE annual reports, financial-results announcements and investor presentations.
- Per-company discovery, download and extraction lifecycle tracking.
- Document downloading with integrity verification.
- SHA-256 document identification.
- PDF text extraction and page-level storage.

### 3. Financial Intelligence
- Generalized financial candidate extraction from page-level PDF text.
- Evidence-linked financial records with source hash, page and URL traceability.
- Source-page re-parsing and evidence consistency validation.
- Duplicate-conflict detection; conflicting values remain pending review.
- Accounting relationship checks when all operands are present in the same statement context.
- Year-over-year growth analysis.
- Profitability and margin analysis.
- Financial anomaly screening.

### 4. Strategic Intelligence
- Strategic change tracking across annual reports.
- Business expansion and capital allocation analysis.
- Strategic priorities and technology innovation.
- Partnerships, acquisitions and sustainability themes.
- Management outlook and recurring-theme analysis.

### 5. Evidence Intelligence
- Evidence graph with all 57 cohort companies, source-document coverage, extracted-page archives, and page-linked financial and strategic evidence.
- Source traceability.
- Research quality evaluation.
- Evidence-backed research retrieval.

### 6. Advanced Intelligence
- Company Intelligence Scorecard.
- Cross-Company Opportunity Radar.
- Agent Task Ledger.
- Research session and follow-up memory.
- Offline evidence-first research capabilities.

## Technology Stack

- **Language:** Python
- **Frontend:** Streamlit
- **Database:** MongoDB
- **Document Processing:** PyMuPDF
- **Data Analysis:** Pandas, NetworkX
- **Web Extraction:** Requests, BeautifulSoup
- **Configuration:** Python Dotenv

## Project Structure

```text
CompanyLens/
├── backend/
├── config/
├── database/
├── frontend/
├── intelligence/
├── models/
├── pipeline/
├── scripts/
├── utils/
├── data/
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

## Installation

### Prerequisites

- Python 3.13
- MongoDB Atlas or a compatible MongoDB deployment
- Git

### 1. Clone the repository

```bash
git clone --branch final-57-company-integration https://github.com/shveni-vora/company_lens.git
cd company_lens
```

### 2. Create a virtual environment

```bash
python -m venv .venv
```

Activate it on Windows:

```powershell
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a local `.env` file containing your MongoDB connection configuration.

```dotenv
MONGODB_URI=your_mongodb_connection_string
DATABASE_NAME=Company_Lens
```

Never commit `.env` or publish actual credentials.

### 5. Launch the application

```bash
python main.py
```

Alternatively:

```bash
streamlit run frontend/app.py
```

### Run the NIFTY 100 ingestion pipeline

After configuring MongoDB and synchronizing the NIFTY 100 registry, run:

```bash
python -m pipeline.nifty100_batch_pipeline
```

Optional modes:

```bash
python -m pipeline.nifty100_batch_pipeline --discovery-only
python -m pipeline.nifty100_batch_pipeline --limit 5
python -m pipeline.nifty100_batch_pipeline --skip-strategic
```

The batch pipeline uses NSE's public website filing interfaces to discover annual reports and relevant financial announcements. It then reuses the existing task-integrated downloader and PDF page extractor company by company. It records source failures and per-company lifecycle status rather than treating unavailable sources as companies with no filings.

NSE's website JSON interfaces are not a versioned public developer API and may change or restrict automated access. The pipeline does not bypass access controls; source failures are retained in the company coverage status.

## Final Project Scope and Current Status

The final Company Lens submission covers **57 companies**. The original NIFTY 100 registry remains in MongoDB, but the other 43 companies are outside the current evaluation cohort. The cohort is frozen to the first 57 symbols selected by the original alphabetically sorted batch run (ending at KOTAKBANK). Missing registry entries are reported; no substitute companies are silently added. The cohort is kept consistent across the dashboard, portfolio reports and batch runner.

### Financial intelligence workflow

1. `python -m pipeline.generalized_financial_extractor` runs a **read-only preview** against existing page-level PDF text and reports conservative metric candidates.
2. `python -m pipeline.generalized_financial_extractor --write` persists candidates as **pending** records. It never marks them validated.
3. `python -m pipeline.generalized_financial_validator` previews source-page, evidence consistency, duplicate-conflict and available accounting checks.
4. `python -m pipeline.generalized_financial_validator --write` persists the validation outcomes.
5. `python -m intelligence.financial_analyzer` generates generalized company-level performance reports from validated, non-superseded data.
6. `python -m intelligence.financial_anomaly_detector` generates company-level deterministic screening reports from those performance reports.

The PDF text parser is intentionally conservative: it requires explicit period labels, a detectable consolidated/standalone basis, a recognized unit and an unambiguous two-value metric row. Ambiguous or unsupported rows are skipped rather than guessed. The current generalized extractor is a PDF-text fallback; **structured XBRL ingestion is not yet implemented** and must not be claimed as available. XBRL facts should be added through a separately validated ingestion path when a usable XBRL source is available.

### One-command intelligence refresh

The recommended refresh command is:

- `python -m pipeline.run_project_intelligence` — read-only preview.
- `python -m pipeline.run_project_intelligence --write` — after MongoDB writes are restored, persist candidates, validate evidence, generate performance and anomaly reports, evaluate stored research quality, then refresh Scorecard, Opportunity Radar and Evidence Graph.

This refresh does not rerun filing discovery, downloads or PDF page extraction. The slow Strategic Change Tracker can be included explicitly with `--include-strategic`; without that flag it is not rerun. Use `--include-strategic` without `--write` for a read-only cohort preview. Do not use write mode while the Atlas quota is exhausted.

### Portfolio intelligence and dashboard

- Strategic Change Tracker retains its evidence-backed, context-matching approach and its documented limitations.
- Company Intelligence Scorecard, Cross-Company Opportunity Radar and Evidence Graph are scoped to the 57-company cohort.
- A company with missing inputs is shown as partial or insufficient; missing information is not converted into a zero score.
- Opportunity priority scores are heuristic prioritisation indicators, not probabilities.
- Financial anomaly findings are screening signals, not proof of misconduct.
- The dashboard remains Streamlit-based and is intended for local execution.
- AI Research uses evidence-first retrieval and the existing offline mock orchestration. Paid live-API research is not enabled. Generated answers remain visible in the current Streamlit session if MongoDB cannot save the research record; session persistence still requires database write access.

### Data and operational limitations

MongoDB Atlas previously reached its 512 MB write quota and blocked writes. Existing records have been preserved. Do not restart the batch pipeline or run commands with `--write` until MongoDB write access is restored. Read-only previews and source-code checks do not require a database write.

The project does not claim that all 57 companies have complete validated financial metrics or strategic reports. Coverage is reported from stored records, and unavailable, ambiguous, conflicting or unvalidated inputs must remain visibly identified.

### Run locally

```powershell
python main.py
```

Or:

```powershell
streamlit run frontend/app.py
```

The default batch runner is limited to the 57-company project cohort:

```powershell
python -m pipeline.nifty100_batch_pipeline
```

Do not run the batch command while the MongoDB write quota remains exhausted.

## Project Documentation

- [Intelligence Module Guide](docs/INTELLIGENCE_MODULE_GUIDE.md)
- [Deployment Guide](docs/DEPLOYMENT_GUIDE.md)
- Read-only final acceptance audit: `python -m intelligence.final_project_audit`

## Important Disclaimer

Company Lens is an informational corporate research and analytical platform. Its outputs are not investment recommendations, guarantees of financial performance or substitutes for independent professional judgement.

## Author

**Shveni Vora**

Project: Company Lens

Repository: https://github.com/shveni-vora/company_lens