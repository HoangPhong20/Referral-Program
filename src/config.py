from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = PROJECT_ROOT / "dataset"
OUTPUT_DIR = PROJECT_ROOT / "output"
DOCS_DIR = PROJECT_ROOT / "docs"

SOURCE_FILES = {
    "lead_logs": DATASET_DIR / "lead_log.csv",
    "paid_transactions": DATASET_DIR / "paid_transactions.csv",
    "referral_rewards": DATASET_DIR / "referral_rewards.csv",
    "user_logs": DATASET_DIR / "user_logs.csv",
    "user_referral_logs": DATASET_DIR / "user_referral_logs.csv",
    "user_referral_statuses": DATASET_DIR / "user_referral_statuses.csv",
    "user_referrals": DATASET_DIR / "user_referrals.csv",
}

REPORT_COLUMNS = [
    "referral_details_id",
    "referral_id",
    "referral_source",
    "referral_source_category",
    "referral_at",
    "referrer_id",
    "referrer_name",
    "referrer_phone_number",
    "referrer_homeclub",
    "referee_id",
    "referee_name",
    "referee_phone",
    "referral_status",
    "num_reward_days",
    "transaction_id",
    "transaction_status",
    "transaction_at",
    "transaction_location",
    "transaction_type",
    "updated_at",
    "reward_granted_at",
    "is_business_logic_valid",
]
