# Engineering Runbook

## Purpose

This runbook explains how to run the referral pipeline and validate generated outputs in local Python or Docker.

## Prerequisites

- Python 3.11+
- `pip`
- Docker Desktop or Docker Engine (optional, for containerized execution)

## Local execution

1. Open terminal in project root.
2. Create and activate virtual environment.
3. Install dependencies.
4. Run pipeline with `python your_script.py`.

Example:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python your_script.py
```

Generated files:

- `output/referral_validation_report.csv`
- `docs/profiling_report.csv`
- `docs/data_dictionary.xlsx`

## Docker execution

Build image:

```bash
docker build -t referral-pipeline .
```

Run with host-mounted folders:

```bash
docker run --rm -v "${PWD}/output:/app/output" -v "${PWD}/docs:/app/docs" referral-pipeline
```

PowerShell:

```powershell
docker run --rm -v "${PWD}\\output:/app/output" -v "${PWD}\\docs:/app/docs" referral-pipeline
```

## Operational notes

- Container writes report to `/app/output` and docs to `/app/docs`.
- Host volume mounts ensure files are available outside container after run.
- Profiling output is column-level (one row per source column), not referral-level.
- No network credentials are required for the current local-file workflow.

## If cloud upload is added later

- Use environment variables or secret manager.
- Never hardcode credentials in source code.
- Document required variables and access policy before enabling upload.
