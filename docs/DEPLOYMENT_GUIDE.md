# Company Lens Deployment Guide

## Runtime

- Python: 3.13
- Application: Streamlit
- Entry point: `frontend/app.py`
- Dependencies: `requirements.txt`
- Database: MongoDB Atlas (or a compatible MongoDB deployment)
- Database name used for this project: `Company_Lens`

The dashboard can run in read-only mode when database reads are available. Actions that create research sessions, persist research, save reports, or run ingestion require working MongoDB write access.

## Configure the host

1. Connect the deployment service to the approved Company Lens repository and deployment branch.
2. Set the application entry point to `frontend/app.py`.
3. Use Python 3.13.
4. Install dependencies from `requirements.txt`.
5. Add the following values to the host's secret manager (for Streamlit Community Cloud, use the app's Secrets settings):

```toml
MONGODB_URI = "mongodb+srv://<database-user>:<password>@<cluster-host>/"
DATABASE_NAME = "Company_Lens"
```

The database connector reads process environment variables first and then Streamlit secrets. Do not commit credentials, paste them into source files, or include them in screenshots.

## MongoDB Atlas configuration

- Create a database user with only the database permissions required by the application.
- Configure the Atlas network access list for the deployment host's outbound network. Avoid unrestricted network access unless you have explicitly assessed and accepted that exposure.
- Confirm that the selected cluster has sufficient storage and write capacity before enabling workflows that persist data.
- The earlier Atlas quota issue may still prevent writes. A successful connection or read-only dashboard load does not prove that writes are available.

## Pre-deployment verification

Run these checks in the project environment before publishing:

```powershell
python -m compileall -q database frontend intelligence models pipeline
python -m unittest discover -s tests -v
python -m intelligence.final_project_audit
```

The final project audit and dashboard source-data views are intended to inspect persisted state; they do not replace live UI testing.

## Data refresh workflow

The default project intelligence command is read-only:

```powershell
python -m pipeline.run_project_intelligence
```

A read-only strategic tracker preview can be included:

```powershell
python -m pipeline.run_project_intelligence --include-strategic
```

Only after MongoDB write capacity is confirmed should you run:

```powershell
python -m pipeline.run_project_intelligence --write --include-strategic
```

This writes pending financial candidates, validates them against source pages and evidence records, and refreshes downstream reports. It does not re-run filing discovery, document downloads, or PDF page extraction. Do not run write mode while the Atlas quota is exhausted.

The strategic tracker prefers a local annual-report PDF when present. If the recorded local path is unavailable on the deployment host, it can download the original HTTPS NSE source PDF into a temporary cache and verifies the SHA-256 hash before analysis. Only NSE-hosted HTTPS source URLs are accepted for this fallback, and downloads are capped at 150 MB per PDF.

## Implemented modules and live-data requirements

The dashboard's Module Implementation Register distinguishes implementation from data readiness. All nine core module workflows are implemented, but a module can still show incomplete live coverage when its source inputs are absent:

- Financial trends require validated, non-superseded financial metrics.
- Evidence-based anomaly findings require a generated financial performance report.
- Strategic comparisons require at least two completely extracted annual reports for a company.
- Cross-company themes require traceable source evidence from at least two companies.
- A complete scorecard is shown only when all four score components are available.
- Evidence graph coverage reflects the source archives and evidence records actually stored.
- AI Research uses offline evidence-first orchestration. Paid live-AI API integration is not enabled.

Do not replace missing evidence with fabricated scores or values. An insufficient-data state is a valid result.

## Post-deployment smoke test

1. Open the Overview page and confirm the 57-company cohort and Module Implementation Register.
2. Select ABB and AMBUJACEM in turn.
3. Open Company Explorer and inspect filing/download/extraction lifecycle labels.
4. Run the read-only financial extraction preview.
5. Run read-only anomaly screening.
6. Run the read-only Strategic Intelligence preview.
7. Inspect Opportunity Radar, Scorecard and Evidence Explorer.
8. Submit an AI Research question and confirm the answer remains visible even if session or research persistence is unavailable.
9. Confirm that the dashboard does not show another company's data as the selected company's result.

A deployment is technically online only after the host and database connection work. It is not evidence that every company has complete validated financial or strategic coverage.
