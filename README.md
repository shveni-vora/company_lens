# Company Lens

### Evidence-Driven Corporate Intelligence Platform

Company Lens is a corporate intelligence and financial research platform designed to transform company filings and financial disclosures into structured, traceable and actionable business insights.

It combines financial statement analysis, strategic change detection, evidence management, anomaly screening and cross-company opportunity discovery in a unified research environment.

## Core Capabilities

### 1. Company Registry
- NIFTY 100 company registry.
- MongoDB-backed company information.
- Company metadata synchronization.

### 2. Filing Discovery and Document Processing
- Multi-company filing discovery across the NIFTY 100 universe.
- NSE annual reports, financial-results announcements and investor presentations.
- Per-company discovery, download and extraction lifecycle tracking.
- Document downloading with integrity verification.
- SHA-256 document identification.
- PDF text extraction and page-level storage.

### 3. Financial Intelligence
- Financial metric extraction.
- Evidence-linked financial records.
- Accounting identity validation.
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
- Evidence graph with company, financial, strategic and source-document relationships.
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
git clone --branch github-staging https://github.com/shveni-vora/company_lens.git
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

## Current Development Status

Company Lens has implemented its principal intelligence modules and has undergone module-level testing using Reliance Industries disclosures.

The NIFTY 100 company registry is populated. Financial extraction, validation, financial analysis, strategic analysis, evidence graph construction, scorecard generation and opportunity radar workflows have been exercised.

The NIFTY 100 batch ingestion runner now provides company-wise filing discovery, downloading, PDF page extraction and strategic-analysis orchestration. The dashboard reports discovery, download and extraction coverage separately.

Important implementation boundary: the current coordinate-based financial extractor, financial performance analyzer and anomaly detector remain calibrated to the Reliance pilot dataset. They are not automatically applied to other companies because statement layouts, page locations, reporting periods and units differ. Other companies are not assigned invented financial metrics; their scorecards remain partial or insufficient until validated company-appropriate financial extraction is available.

Remaining development priorities include:

- Generalizing validated financial statement extraction across company reporting formats, preferably using structured XBRL where available.
- Completing broad end-to-end testing against NSE source availability and the user's MongoDB data.
- Evaluating an offline alternative for advanced AI-assisted research.

The availability and completeness of insights depend on the underlying company disclosures and verified evidence.

## Important Disclaimer

Company Lens is an informational corporate research and analytical platform. Its outputs are not investment recommendations, guarantees of financial performance or substitutes for independent professional judgement.

## Author

**Shveni Vora**

Project: Company Lens

Repository: https://github.com/shveni-vora/company_lens