# Engineering Runbook

## Purpose

This runbook explains how engineers can set up the environment, execute the referral pipeline, and collect outputs from either a local Python environment or Docker.

## Prerequisites

- Python 3.11+
- `pip`
- Docker Desktop or Docker Engine if you want to run the containerized version

## Local execution

1. From the project root, create and activate a virtual environment.
2. Install dependencies with `pip install -r requirements.txt`.
3. Confirm the input files are present under `dataset/`.
4. Run `python your_script.py`.

Generated files:

- `output/referral_validation_report.csv`
- `docs/profiling_report.csv`
- `docs/data_dictionary.xlsx`

## Profiling only

Run `python profile_data.py` when you only need the source-table profiling output.

## Docker execution

Build:

```bash
docker build -t referral-pipeline .
```

Run with host-mounted output folders:

```bash
docker run --rm -v "${PWD}/output:/app/output" -v "${PWD}/docs:/app/docs" referral-pipeline
```

PowerShell:

```powershell
docker run --rm -v "${PWD}\\output:/app/output" -v "${PWD}\\docs:/app/docs" referral-pipeline
```

## Operational notes

- The container writes report files to `/app/output` and documentation files to `/app/docs`.
- The host mounts in the example commands ensure those files remain available after the container exits.
- The code is written with Pandas for the actual transformation. `pyspark` is installed in the image to satisfy the dependency requirement and allow future extension if the dataset grows.
- No network access or secret configuration is needed for the current implementation.

## If cloud storage is added later

- Use environment variables, mounted cloud credential files, or your platform secret manager.
- Keep credentials out of the repository and out of the Python source code.
- Document the exact expected variables in this runbook before enabling any upload step.
