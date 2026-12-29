# HarvestIQ — Independent prototype

An AI-assisted Python development and learning project for Rahib Bhojani. It is a provisional implementation, not an approved course release or replacement for the official team repository.

## Features
- Read-only source audit and per-row reconciliation
- Conservative normalization, Pandera validation, DuckDB over Parquet
- Weighted net-realisation analysis and matched market comparisons
- Market price provenance and coverage validation
- Streamlit dashboard, synthetic automated tests, Docker and CI configuration

## Local setup (Windows)
Run these commands from the project root. Python 3.12 is the reference runtime; 3.13 was used locally for the dashboard.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -q
python -m harvestiq.build --client-zip "C:\path\to\approved-client-source.zip"
python -m streamlit run app.py
```

On a machine with Python 3.13 instead, use `py -3.13 -m venv .venv`. The client source archive must contain the expected monthly files. A clone has **no client data or generated outputs**. Use locally authorized inputs; never upload them here. A supplied local preview package can run the dashboard using its existing private outputs.

## Privacy and release
Do not publish source datasets, client documents, personal identifiers, derived transaction tables, credentials or output logs. The repository is private. Public market history, outstanding rule decisions, client acceptance, performance checks, and mentor approval of a separate submission are pending. Final submission must comply with the team's repository rule and honestly disclose AI assistance.

See [architecture](docs/ARCHITECTURE.md) and [release checklist](docs/RELEASE_CHECKLIST.md).
