# Referral Program Profiling and Fraud Validation

This project reads the CSV files in `dataset/`, profiles all source tables, transforms referral data into a cleaned analytical dataset, and generates a fraud-validation report for the referral program.

## Project structure

```text
referral-project/
├── dataset/
├── output/
├── src/
│   ├── main.py
│   ├── profiling.py
│   ├── utils.py
│   └── config.py
├── docs/
│   ├── data_dictionary.xlsx
│   └── profiling_report.csv
├── Dockerfile
├── requirements.txt
└── README.md
```

## Generated deliverables

- `output/referral_validation_report.csv`: final report with 46 rows.
- `docs/profiling_report.csv`: null count, distinct count, data type, and sample values for all source columns.
- `docs/data_dictionary.xlsx`: business-friendly column dictionary for the final report.

## Run locally

1. Create and activate a Python virtual environment.
2. Install dependencies:

```bash
pip install -r requirements.txt
```

3. Run the full pipeline:

```bash
python your_script.py
```

## Run with Docker

Build:

```bash
docker build -t referral-pipeline .
```

Run and keep outputs on the host:

```bash
docker run --rm -v "${PWD}/output:/app/output" -v "${PWD}/docs:/app/docs" referral-pipeline
```

PowerShell:

```powershell
docker run --rm -v "${PWD}\\output:/app/output" -v "${PWD}\\docs:/app/docs" referral-pipeline
```

## Business logic summary

- Valid reward path: reward exists, status is `Berhasil`, transaction is `PAID` and `NEW`, transaction is after referral creation, both are in the same month, referrer membership is still active, referrer is not deleted, and reward grant evidence exists.
- Valid non-reward path: status is `Menunggu` or `Tidak Berhasil` and reward is not assigned.
- Invalid patterns include reward on non-successful referrals, missing transaction for rewarded referrals, success without reward, transaction before referral, reward granted without configured reward, and successful referrals from deleted referrers.

## Notes

- UTC timestamps are converted to local time using the best available timezone from transaction, lead, or referrer data.
- `reward_value` such as `10 days` is standardized into `num_reward_days = 10`.
- No secrets or credentials are used in this implementation.
