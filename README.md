# Referral Program Profiling and Fraud Validation

This project loads referral-related CSV files, profiles source data quality, applies cleaning and business validation rules, and exports a final referral validation report.

## Project structure

```text
referral-project/
|-- dataset/
|-- output/
|-- src/
|   |-- main.py
|   |-- profiling.py
|   |-- utils.py
|   `-- config.py
|-- docs/
|   |-- ENGINEERING_RUNBOOK.md
|   |-- data_dictionary.xlsx
|   `-- profiling_report.csv
|-- Dockerfile
|-- requirements.txt
|-- your_script.py
`-- README.md
```

## Generated deliverables

- `output/referral_validation_report.csv`: final report (46 rows expected).
- `docs/profiling_report.csv`: source profiling with null and distinct counts per column.
- `docs/data_dictionary.xlsx`: business-facing data dictionary for report columns.

## Final report highlights

- `is_business_logic_valid` (boolean): final decision from valid/invalid referral rules.
- `reward_granted_flag` (boolean): indicates whether reward-grant evidence was found in logs.
- `reward_granted_at` (datetime/blank): latest local timestamp of reward grant evidence.

## Run locally

1. Create and activate a virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run pipeline:

```bash
python your_script.py
```

## Run with Docker

Build image:

```bash
docker build -t referral-pipeline .
```

Run container and persist outputs on host:

```bash
docker run --rm -v "${PWD}/output:/app/output" -v "${PWD}/docs:/app/docs" referral-pipeline
```

PowerShell:

```powershell
docker run --rm -v "${PWD}\\output:/app/output" -v "${PWD}\\docs:/app/docs" referral-pipeline
```

## Business logic summary

- Valid path 1: successful rewarded referral with a compliant paid NEW transaction, correct timing, active membership, non-deleted referrer, and reward-grant evidence.
- Valid path 2: pending/failed referral with no reward assigned.
- Invalid patterns include reward/status mismatch, reward without transaction, success without reward, transaction before referral, and additional fraud-risk inconsistencies.

## Notes

- All source timestamps are treated as UTC, then converted to local time using available timezone context.
- `reward_value` text such as `10 days` is standardized into numeric `num_reward_days`.
- No credentials are embedded in source code.
