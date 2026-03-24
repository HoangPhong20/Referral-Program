from __future__ import annotations

import pandas as pd

from src.utils import load_source_tables


def profile_tables(tables: dict[str, pd.DataFrame]) -> pd.DataFrame:
    profile_rows: list[dict[str, object]] = []

    for table_name, df in tables.items():
        # Profiling is produced at the column level:
        # one output row represents one source column in one source table.
        row_count = df.shape[0]
        for column in df.columns:
            series = df[column]
            non_null = series.dropna()
            # avoid converting entire series to str; only convert the small sample
            sample_list = non_null.head(3).astype(str).tolist() if not non_null.empty else []
            profile_rows.append(
                {
                    "table_name": table_name,
                    "column_name": column,
                    "row_count": int(row_count),
                    "data_type": str(series.dtype),
                    "null_count": int(series.isna().sum()),
                    "null_percentage": round(float(series.isna().mean() * 100), 2) if row_count > 0 else 0.0,
                    "distinct_count": int(non_null.nunique(dropna=True)),
                    "sample_values": " | ".join(sample_list),
                }
            )

    return pd.DataFrame(profile_rows).sort_values(["table_name", "column_name"]).reset_index(drop=True)


def run_profiling() -> pd.DataFrame:
    # Load the raw source files and calculate profiling statistics required by the task.
    tables = load_source_tables()
    return profile_tables(tables)
