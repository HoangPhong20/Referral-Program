from __future__ import annotations

from src.profiling import run_profiling
from src.utils import build_referral_report, load_source_tables, write_outputs


def main() -> None:
    try:
        # 1. Profile source tables first so data quality issues are visible before transformation.
        profiling_report = run_profiling()

        # 2. Load all CSV inputs into memory as Pandas DataFrames.
        tables = load_source_tables()

        # 3. Build the final referral report with cleaning, joining, timezone conversion,
        #    and fraud/business-rule validation applied.
        outputs = build_referral_report(tables)

        # 4. Persist the report and documentation artifacts for submission.
        write_outputs(outputs, profiling_report)
    except Exception as exc:
        # minimal, clear error message for failures
        print(f"Pipeline failed: {exc}")
        raise


if __name__ == "__main__":
    main()
