from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from src.config import DOCS_DIR, OUTPUT_DIR, REPORT_COLUMNS, SOURCE_FILES


NULL_TOKENS = ["null", "NULL", "None", ""]
STATUS_SUCCESS = "Berhasil"
STATUS_PENDING = "Menunggu"
STATUS_FAILED = "Tidak Berhasil"
UNKNOWN_TEXT = "Unknown"
NOT_AVAILABLE = "Not Available"
NOT_GRANTED = "Not Granted"


@dataclass
class PipelineOutputs:
    report: pd.DataFrame
    profiling_report: pd.DataFrame


def ensure_directory(path: Path) -> None:
    # Create output folders only when needed so the project can start from a clean state.
    path.mkdir(parents=True, exist_ok=True)


def load_source_tables() -> dict[str, pd.DataFrame]:
    """Load every required CSV and fail fast when a source is missing or unreadable."""
    tables: dict[str, pd.DataFrame] = {}
    for name, path in SOURCE_FILES.items():
        if not Path(path).exists():
            raise FileNotFoundError(f"Required source file is missing: {path}")
        tables[name] = pd.read_csv(path, na_values=NULL_TOKENS, keep_default_na=True, low_memory=False)
    return tables


def latest_by(df: pd.DataFrame, subset: list[str], order_columns: list[str]) -> pd.DataFrame:
    # Many source tables behave like logs/history tables.
    # We keep the latest record per business key to avoid duplicates in the final join.
    ordered = df.sort_values(order_columns).drop_duplicates(subset=subset, keep="last")
    return ordered.reset_index(drop=True)

def initcap_text(value: object) -> str:
    # Apply an Initcap-style transformation for business-facing text fields.
    # Club names are intentionally handled elsewhere so their original uppercase format is preserved.
    if pd.isna(value):
        return UNKNOWN_TEXT
    text = str(value).strip()
    if not text:
        return UNKNOWN_TEXT
    return " ".join(token.capitalize() for token in text.split())

def normalize_display_text(series: pd.Series, default_text: str) -> pd.Series:
    # Replace missing and empty text values with explicit business-friendly placeholders.
    return series.fillna(default_text).replace("", default_text)


def format_datetime(series: pd.Series, missing_text: str = NOT_AVAILABLE) -> pd.Series:
    """Format local datetimes for CSV output while avoiding blank/null fields."""
    return series.dt.strftime("%Y-%m-%d %H:%M:%S").fillna(missing_text)


def convert_series_timezone(series: pd.Series, timezone_series: pd.Series) -> pd.Series:
    """
    Convert tz-aware UTC timestamps into local naive timestamps.
    The conversion is grouped by timezone value so the logic stays vectorized enough for Pandas.
    """
    if series.empty:
        return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")

    tzs = timezone_series.fillna("UTC")
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    non_null_mask = ~series.isna()
    if not non_null_mask.any():
        return result

    non_null_idx = series[non_null_mask].index
    for tz in tzs.loc[non_null_idx].unique():
        idx = tzs.loc[non_null_idx][tzs.loc[non_null_idx] == tz].index
        try:
            converted = series.loc[idx].dt.tz_convert(str(tz)).dt.tz_localize(None)
        except Exception:
            converted = series.loc[idx].dt.tz_convert("UTC").dt.tz_localize(None)
        result.loc[idx] = converted
    return result


def aggregate_logs_by_key(logs: pd.DataFrame, key_column: str, output_key: str) -> pd.DataFrame:
    """Collapse log history to one row per join key."""
    relevant_logs = logs[logs[key_column].notna()].copy()
    if relevant_logs.empty:
        return pd.DataFrame(
            columns=[output_key, "reward_granted_at_utc", "reward_granted_flag", "latest_referral_log_id"]
        )

    latest_log = latest_by(relevant_logs, [key_column], ["created_at", "id"]).rename(
        columns={"id": "latest_referral_log_id", key_column: output_key}
    )

    # Some referrals have multiple log records, so we retain:
    # - the latest log id for traceability
    # - the latest timestamp where reward was granted
    # - a boolean that tells us whether reward was ever granted
    reward_granted = (
        relevant_logs[relevant_logs["is_reward_granted"]]
        .groupby(key_column, dropna=False)["created_at"]
        .max()
        .rename("reward_granted_at_utc")
        .reset_index()
        .rename(columns={key_column: output_key})
    )
    reward_flag = (
        relevant_logs.groupby(key_column, dropna=False)["is_reward_granted"]
        .any()
        .rename("reward_granted_flag")
        .reset_index()
        .rename(columns={key_column: output_key})
    )

    return (
        latest_log[[output_key, "latest_referral_log_id"]]
        .merge(reward_granted, on=output_key, how="left")
        .merge(reward_flag, on=output_key, how="left")
    )


def prepare_tables(tables: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """
    Standardize data types and reduce history tables to their latest business state.
    This keeps the final join at one row per referral.
    """
    prepared = {name: df.copy() for name, df in tables.items()}

    # Convert source timestamps from raw strings into timezone-aware UTC timestamps.
    for column in ["referral_at", "updated_at"]:
        prepared["user_referrals"][column] = pd.to_datetime(prepared["user_referrals"][column], utc=True)

    # Standardize key columns to nullable integer types so joins remain predictable even with missing values.
    prepared["user_referrals"]["user_referral_status_id"] = prepared["user_referrals"]["user_referral_status_id"].astype("Int64")
    prepared["user_referrals"]["referral_reward_id"] = prepared["user_referrals"]["referral_reward_id"].astype("Int64")

    # Normalize log booleans and timestamps used later for reward validation.
    prepared["user_referral_logs"]["created_at"] = pd.to_datetime(prepared["user_referral_logs"]["created_at"], utc=True)
    prepared["user_referral_logs"]["is_reward_granted"] = (
        prepared["user_referral_logs"]["is_reward_granted"].astype(str).str.upper().eq("TRUE")
    )

    # Membership dates are compared against transaction dates in the business rules.
    prepared["user_logs"]["membership_expired_date"] = pd.to_datetime(
        prepared["user_logs"]["membership_expired_date"], errors="coerce"
    )
    prepared["user_logs"]["is_deleted"] = prepared["user_logs"]["is_deleted"].astype(str).str.lower().eq("true")

    # Reward values arrive as strings such as "10 days"; extract the numeric portion for validation/reporting.
    prepared["user_referral_statuses"]["id"] = prepared["user_referral_statuses"]["id"].astype("Int64")
    prepared["referral_rewards"]["id"] = prepared["referral_rewards"]["id"].astype("Int64")
    prepared["referral_rewards"]["num_reward_days"] = (
        prepared["referral_rewards"]["reward_value"].astype(str).str.extract(r"(\d+)")[0].astype("Int64")
    )

    prepared["paid_transactions"]["transaction_at"] = pd.to_datetime(
        prepared["paid_transactions"]["transaction_at"], utc=True
    )
    prepared["lead_logs"]["created_at"] = pd.to_datetime(prepared["lead_logs"]["created_at"], utc=True)

    # Reduce history tables to the latest business state to keep the final report at one row per referral.
    prepared["user_logs"] = latest_by(prepared["user_logs"], ["user_id"], ["id"])
    prepared["lead_logs"] = latest_by(prepared["lead_logs"], ["lead_id"], ["created_at", "id"])
    prepared["paid_transactions"] = latest_by(prepared["paid_transactions"], ["transaction_id"], ["transaction_at"])

    # Prepare reward-grant evidence using both possible log keys found in the source system.
    prepared["user_referral_logs_by_referral"] = aggregate_logs_by_key(
        prepared["user_referral_logs"], "user_referral_id", "referral_id"
    )
    prepared["user_referral_logs_by_transaction"] = aggregate_logs_by_key(
        prepared["user_referral_logs"], "source_transaction_id", "transaction_id"
    )

    return prepared


def derive_source_category(row: pd.Series) -> str:
    # Implement the exact source-category mapping requested in the assignment.
    if row["referral_source"] == "User Sign Up":
        return "Online"
    if row["referral_source"] == "Draft Transaction":
        return "Offline"
    if row["referral_source"] == "Lead":
        return row["lead_source_category"] if pd.notna(row["lead_source_category"]) else UNKNOWN_TEXT
    return UNKNOWN_TEXT


def derive_referral_timezone(row: pd.Series) -> str:
    # Use the best available timezone in business order:
    # transaction timezone -> lead timezone -> referrer home-club timezone -> UTC fallback.
    for value in [row.get("timezone_transaction"), row.get("lead_timezone"), row.get("referrer_timezone")]:
        if pd.notna(value):
            return str(value)
    return "UTC"


def build_validation_detail(report: pd.DataFrame) -> pd.DataFrame:
    """Evaluate the required valid and invalid business scenarios."""
    # These intermediate boolean flags make the business rules readable and auditable.
    reward_days = report["num_reward_days"].fillna(0)
    referral_status = report["referral_status"].fillna("")
    transaction_present = report["transaction_id"].notna()
    transaction_paid = report["transaction_status_raw"].fillna("").str.upper().eq("PAID")
    transaction_new = report["transaction_type_raw"].fillna("").str.upper().eq("NEW")
    transaction_after_referral = report["transaction_at_local"].notna() & report["referral_at_local"].notna() & (
        report["transaction_at_local"] > report["referral_at_local"]
    )
    same_month = report["transaction_at_local"].notna() & report["referral_at_local"].notna() & (
        report["transaction_at_local"].dt.to_period("M") == report["referral_at_local"].dt.to_period("M")
    )
    membership_active = report["referrer_membership_expired_date"].notna() & report["transaction_at_local"].notna() & (
        report["referrer_membership_expired_date"].dt.date >= report["transaction_at_local"].dt.date
    )
    referrer_not_deleted = ~report["referrer_is_deleted"].astype("boolean").fillna(True)
    reward_granted = report["reward_granted_flag"].astype("boolean").fillna(False)

    # Valid condition 1: rewarded, successful referral with a compliant paid NEW transaction
    # and an eligible referrer account.
    valid_success = (
        reward_days.gt(0)
        & referral_status.eq(STATUS_SUCCESS)
        & transaction_present
        & transaction_paid
        & transaction_new
        & transaction_after_referral
        & same_month
        & membership_active
        & referrer_not_deleted
        & reward_granted
    )
    # Valid condition 2: pending/failed referral with no assigned reward.
    valid_no_reward = referral_status.isin([STATUS_PENDING, STATUS_FAILED]) & reward_days.eq(0)

    # Invalid conditions from the assignment plus extra risk checks found during implementation.
    invalid_reward_without_success = reward_days.gt(0) & ~referral_status.eq(STATUS_SUCCESS)
    invalid_reward_without_transaction = reward_days.gt(0) & ~transaction_present
    invalid_missing_reward_with_paid_transaction = reward_days.eq(0) & transaction_present & transaction_paid & transaction_after_referral
    invalid_success_without_reward = referral_status.eq(STATUS_SUCCESS) & reward_days.eq(0)
    invalid_transaction_before_referral = report["transaction_at_local"].notna() & report["referral_at_local"].notna() & (
        report["transaction_at_local"] < report["referral_at_local"]
    )
    invalid_reward_granted_without_reward = reward_granted & reward_days.eq(0)
    invalid_deleted_referrer_success = referral_status.eq(STATUS_SUCCESS) & report["referrer_is_deleted"].astype("boolean").fillna(False)

    invalid_any = (
        invalid_reward_without_success
        | invalid_reward_without_transaction
        | invalid_missing_reward_with_paid_transaction
        | invalid_success_without_reward
        | invalid_transaction_before_referral
        | invalid_reward_granted_without_reward
        | invalid_deleted_referrer_success
    )

    detail = pd.DataFrame(
        {
            "referral_id": report["referral_id"],
            "valid_success_path": valid_success,
            "valid_non_reward_path": valid_no_reward,
            "invalid_reward_without_success": invalid_reward_without_success,
            "invalid_reward_without_transaction": invalid_reward_without_transaction,
            "invalid_missing_reward_with_paid_transaction": invalid_missing_reward_with_paid_transaction,
            "invalid_success_without_reward": invalid_success_without_reward,
            "invalid_transaction_before_referral": invalid_transaction_before_referral,
            "invalid_reward_granted_without_reward": invalid_reward_granted_without_reward,
            "invalid_deleted_referrer_success": invalid_deleted_referrer_success,
        }
    )
    # Final boolean flag consumed by the business-facing report.
    detail["is_business_logic_valid"] = (valid_success | valid_no_reward) & ~invalid_any
    return detail


def build_referral_report(tables: dict[str, pd.DataFrame]) -> PipelineOutputs:
    """
    Build the final one-row-per-referral report.
    Reward evidence is linked by referral_id first, then supplemented by source_transaction_id
    when the log table contains that alternate key.
    """
    prepared = prepare_tables(tables)

    referrals = prepared["user_referrals"].copy()
    statuses = prepared["user_referral_statuses"][["id", "description"]].rename(
        columns={"id": "user_referral_status_id", "description": "referral_status"}
    )
    rewards = prepared["referral_rewards"][["id", "num_reward_days"]].rename(columns={"id": "referral_reward_id"})
    transactions = prepared["paid_transactions"].rename(
        columns={
            "transaction_status": "transaction_status_raw",
            "transaction_at": "transaction_at_utc",
            "transaction_location": "transaction_location_raw",
            "transaction_type": "transaction_type_raw",
        }
    )
    referrers = prepared["user_logs"].rename(
        columns={
            "user_id": "referrer_id",
            "name": "referrer_name_raw",
            "phone_number": "referrer_phone_number_raw",
            "homeclub": "referrer_homeclub",
            "timezone_homeclub": "referrer_timezone",
            "membership_expired_date": "referrer_membership_expired_date",
            "is_deleted": "referrer_is_deleted",
        }
    )
    leads = prepared["lead_logs"].rename(
        columns={
            "lead_id": "referee_id",
            "source_category": "lead_source_category",
            "timezone_location": "lead_timezone",
        }
    )
    referral_logs_by_referral = prepared["user_referral_logs_by_referral"]
    referral_logs_by_transaction = prepared["user_referral_logs_by_transaction"].rename(
        columns={
            "reward_granted_at_utc": "reward_granted_at_utc_from_transaction",
            "reward_granted_flag": "reward_granted_flag_from_transaction",
            "latest_referral_log_id": "latest_referral_log_id_from_transaction",
        }
    )

    # Join all sources onto the referral grain. Left joins are used so every referral is preserved.
    report = (
        referrals
        .merge(statuses, on="user_referral_status_id", how="left")
        .merge(rewards, on="referral_reward_id", how="left")
        .merge(transactions, on="transaction_id", how="left")
        .merge(referrers, on="referrer_id", how="left")
        .merge(leads[["referee_id", "lead_source_category", "lead_timezone"]], on="referee_id", how="left")
        .merge(referral_logs_by_referral, on="referral_id", how="left")
        .merge(referral_logs_by_transaction, on="transaction_id", how="left")
    )

    # Reward log evidence can come from either referral_id-based logs or source_transaction_id-based logs.
    report["reward_granted_at_utc"] = report["reward_granted_at_utc"].combine_first(
        report["reward_granted_at_utc_from_transaction"]
    )
    report["reward_granted_flag"] = (
        report["reward_granted_flag"].astype("boolean").fillna(False)
        | report["reward_granted_flag_from_transaction"].astype("boolean").fillna(False)
    )
    report["latest_referral_log_id"] = report["latest_referral_log_id"].combine_first(
        report["latest_referral_log_id_from_transaction"]
    )

    report["referral_details_id"] = range(1, len(report) + 1)
    report["referral_source_category"] = report.apply(derive_source_category, axis=1)
    report["referral_timezone"] = report.apply(derive_referral_timezone, axis=1)

    # Convert UTC timestamps into their business-local timestamps before reporting or rule evaluation.
    report["referral_at_local"] = convert_series_timezone(report["referral_at"], report["referral_timezone"])
    report["updated_at_local"] = convert_series_timezone(report["updated_at"], report["referral_timezone"])
    report["transaction_at_local"] = convert_series_timezone(
        report["transaction_at_utc"], report["timezone_transaction"].fillna(report["referral_timezone"])
    )
    report["reward_granted_at_local"] = convert_series_timezone(report["reward_granted_at_utc"], report["referral_timezone"])

    validation_detail = build_validation_detail(report)
    report["is_business_logic_valid"] = validation_detail["is_business_logic_valid"]

    # Business-facing output should not expose raw nulls, empty strings, or source-system formatting.
    report["referral_source"] = report["referral_source"].apply(initcap_text)
    report["referral_source_category"] = report["referral_source_category"].apply(initcap_text)
    report["referral_status"] = report["referral_status"].apply(initcap_text)
    report["transaction_status"] = report["transaction_status_raw"].fillna(NOT_AVAILABLE).apply(initcap_text)
    report["transaction_type"] = report["transaction_type_raw"].fillna(NOT_AVAILABLE).apply(initcap_text)
    report["transaction_location"] = normalize_display_text(report["transaction_location_raw"], NOT_AVAILABLE)
    report["referrer_name"] = normalize_display_text(report["referrer_name_raw"], UNKNOWN_TEXT)
    report["referrer_phone_number"] = normalize_display_text(report["referrer_phone_number_raw"], UNKNOWN_TEXT)
    report["referrer_homeclub"] = normalize_display_text(report["referrer_homeclub"], UNKNOWN_TEXT)
    report["referee_id"] = normalize_display_text(report["referee_id"], UNKNOWN_TEXT)
    report["referee_name"] = normalize_display_text(report["referee_name"], UNKNOWN_TEXT)
    report["referee_phone"] = normalize_display_text(report["referee_phone"], UNKNOWN_TEXT)
    report["referral_id"] = normalize_display_text(report["referral_id"], UNKNOWN_TEXT)
    report["referrer_id"] = normalize_display_text(report["referrer_id"], UNKNOWN_TEXT)
    report["transaction_id"] = normalize_display_text(report["transaction_id"], NOT_AVAILABLE)
    report["num_reward_days"] = report["num_reward_days"].fillna(0).astype(int)

    # Keep only the required output schema and enforce a stable column order for submission.
    final_report = pd.DataFrame(
        {
            "referral_details_id": report["referral_details_id"].astype(int),
            "referral_id": report["referral_id"],
            "referral_source": report["referral_source"],
            "referral_source_category": report["referral_source_category"],
            "referral_at": format_datetime(report["referral_at_local"]),
            "referrer_id": report["referrer_id"],
            "referrer_name": report["referrer_name"],
            "referrer_phone_number": report["referrer_phone_number"],
            "referrer_homeclub": report["referrer_homeclub"],
            "referee_id": report["referee_id"],
            "referee_name": report["referee_name"],
            "referee_phone": report["referee_phone"],
            "referral_status": report["referral_status"],
            "num_reward_days": report["num_reward_days"],
            "transaction_id": report["transaction_id"],
            "transaction_status": report["transaction_status"],
            "transaction_at": format_datetime(report["transaction_at_local"], missing_text=NOT_AVAILABLE),
            "transaction_location": report["transaction_location"],
            "transaction_type": report["transaction_type"],
            "updated_at": format_datetime(report["updated_at_local"]),
            "reward_granted_at": format_datetime(report["reward_granted_at_local"], missing_text=NOT_GRANTED),
            "is_business_logic_valid": report["is_business_logic_valid"].astype(bool),
        }
    )[REPORT_COLUMNS]

    return PipelineOutputs(
        report=final_report,
        profiling_report=pd.DataFrame(),
    )


def build_data_dictionary() -> pd.DataFrame:
    return pd.DataFrame(
        [
            ["referral_details_id", "Whole Number", "Synthetic row number for the report output.", "Always populated; unique per row in the final report."],
            ["referral_id", "Text", "Unique referral record identifier from the source system.", "One report row is produced for each referral_id."],
            ["referral_source", "Text", "How the referral entered the program, such as user sign up, draft transaction, or lead.", "Formatted for business readability."],
            ["referral_source_category", "Text", "High-level channel grouping for the referral.", "Derived as Online, Offline, or from the lead source category."],
            ["referral_at", "Date Time", "Referral creation time converted from UTC into the best available local timezone.", "Displayed in local business time."],
            ["referrer_id", "Text", "Unique identifier of the existing member who made the referral.", "May show Unknown if the source data is incomplete."],
            ["referrer_name", "Text", "Name of the referrer from the latest available user profile record.", "Current value based on the latest user_logs row per user."],
            ["referrer_phone_number", "Text", "Referrer phone number from the latest available user profile record.", "Current value based on the latest user_logs row per user."],
            ["referrer_homeclub", "Text", "Home club assigned to the referrer.", "Club names stay in the original uppercase format."],
            ["referee_id", "Text", "Unique identifier of the referred prospect or member.", "For lead referrals this may represent the lead identifier."],
            ["referee_name", "Text", "Name of the referred prospect or member.", "Taken from the referral source record."],
            ["referee_phone", "Text", "Phone number of the referred prospect or member.", "Taken from the referral source record."],
            ["referral_status", "Text", "Current business status of the referral.", "Examples include Berhasil, Menunggu, and Tidak Berhasil."],
            ["num_reward_days", "Whole Number", "Reward amount converted into number of reward days.", "0 means no reward was assigned."],
            ["transaction_id", "Text", "Transaction linked to the referral, when available.", "Shows Not Available when no transaction is attached."],
            ["transaction_status", "Text", "Status of the linked transaction.", "Example: Paid."],
            ["transaction_at", "Date Time / Text", "Transaction time converted from UTC into the transaction timezone.", "Shows Not Available when no linked transaction is available."],
            ["transaction_location", "Text", "Club or branch where the linked transaction happened.", "Shows Not Available when no transaction is attached."],
            ["transaction_type", "Text", "Type of linked transaction.", "Example: New."],
            ["updated_at", "Date Time", "Last update time for the referral converted into local timezone.", "Displayed in local business time."],
            ["reward_granted_at", "Date Time / Text", "Latest timestamp when the reward was granted, converted into local timezone.", "Shows Not Granted when no matching reward grant evidence exists."],
            ["is_business_logic_valid", "True/False", "Whether the referral reward passed the implemented fraud-prevention and business validation checks.", "True means the record is consistent with the expected business flow; False means it needs review."],
        ],
        columns=["column_name", "business_data_type", "description", "notes"],
    )


def write_outputs(outputs: PipelineOutputs, profiling_report: pd.DataFrame) -> None:
    # Write all deliverables expected by the take-home instructions.
    ensure_directory(OUTPUT_DIR)
    ensure_directory(DOCS_DIR)

    outputs.report.to_csv(OUTPUT_DIR / "referral_validation_report.csv", index=False)
    profiling_report.to_csv(DOCS_DIR / "profiling_report.csv", index=False)

    with pd.ExcelWriter(DOCS_DIR / "data_dictionary.xlsx", engine="openpyxl") as writer:
        build_data_dictionary().to_excel(writer, sheet_name="report_dictionary", index=False)
