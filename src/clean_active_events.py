
from pathlib import Path
import pandas as pd
from _read_inputs import read_input, prepare_directories

prepare_directories()

ROOT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = ROOT_DIR / "data" / "cleaned"

df = read_input("active_events")

original_count = len(df)

# ==================================================
# STEP 1: STANDARDIZE COLUMN NAMES
# ==================================================

column_mapping = {
    "No": "record_number",
    "UID": "incident_id",
    "Feeder": "feeder",
    "Territory": "territory",
    "Create Time": "create_datetime",
    "Begin time": "begin_datetime",
    "Restore Time": "recorded_restore_datetime",
    "Dur-Hr": "duration_hours",
    "Calls": "calls",
    "Customer": "customers",
    "Unrestored Cust": "unrestored_customers",
    "CH": "customer_hours",
    "Depot": "depot",
    "Rough CH": "rough_customer_hours",
    "Region": "region",
    "Type": "network_type",
    "Size": "customer_size_band"
}

df = df.rename(columns=column_mapping, errors="raise")

# ==================================================
# STEP 2: STANDARDIZE MISSING VALUES
# ==================================================

for column in column_mapping.values():

    values = df[column].astype("string").str.strip()

    df[column] = values.mask(
        values.str.lower().isin([
            "", "null", "<na>"
        ]),
        pd.NA
    )

# ==================================================
# STEP 3: EXCLUDE FORMULA-GENERATED ROWS
# ==================================================

missing_id = df["incident_id"].isna()

core_columns = [
    "record_number",
    "feeder",
    "create_datetime",
    "begin_datetime"
]

missing_id_with_data = (
    missing_id
    & df[core_columns].notna().any(axis=1)
)

assert missing_id_with_data.sum() == 0

excluded_count = missing_id.sum()

df = df.loc[~missing_id].copy()

# ==================================================
# STEP 4: ASSIGN SOURCE SNAPSHOT IDENTIFIERS
# ==================================================

snapshot_mapping = {
    "Events by ETR 2025.12.04 1600 All Events.xlsx":
        "2025-12-04_1600",

    "Events by ETR 2025.12.04 1700 All Events.xlsx":
        "2025-12-04_1700",

    "2026-003 Events by ETR 2026-01-18 0900.xlsx":
        "2026-01-18_0900"
}

df["snapshot_id"] = (
    df["source_file"]
    .map(snapshot_mapping)
    .astype("string")
)

# ==================================================
# STEP 5: STANDARDIZE REPORTED CUSTOMER COUNT
# ==================================================

assert not (
    df["customers"].notna()
    & df["unrestored_customers"].notna()
).any()

df["reported_customer_count"] = (
    df["unrestored_customers"]
    .combine_first(df["customers"])
)

df["customer_count_source_field"] = pd.Series(
    pd.NA,
    index=df.index,
    dtype="string"
)

df.loc[
    df["customers"].notna(),
    "customer_count_source_field"
] = "Customer"

df.loc[
    df["unrestored_customers"].notna(),
    "customer_count_source_field"
] = "Unrestored Cust"

# ==================================================
# STEP 6: VALIDATION
# ==================================================

print("\n--- Active Event Record Validation ---")

print(f"Original records: {original_count:,}")
print(f"Formula-generated rows excluded: {excluded_count:,}")
print(f"Retained incident observations: {len(df):,}")

print("\n--- Snapshot Distribution ---")
print(df["snapshot_id"].value_counts())

print("\n--- Customer Count Source Distribution ---")
print(df["customer_count_source_field"].value_counts())

print("\n--- Missing Value Validation ---")
print(df.isna().sum())

print("\n--- Incident Identifier Validation ---")

valid_ids = df["incident_id"].str.fullmatch(
    r"INC\s+\d+(?:-\d+)?",
    na=False
)

print(f"Standard incident IDs: {valid_ids.sum():,}")
print(f"Distinct incident IDs: {df['incident_id'].nunique():,}")

print(
    f"Duplicate snapshot-incident pairs: "
    f"{df.duplicated(['snapshot_id', 'incident_id']).sum()}"
)

assert original_count == 5141
assert excluded_count == 4538
assert len(df) == 603
assert len(df.columns) == 23

assert valid_ids.all()
assert df["snapshot_id"].notna().all()
assert df["reported_customer_count"].notna().all()

assert not df.duplicated(
    ["snapshot_id", "incident_id"]
).any()

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 7: STANDARDIZE DATETIME COLUMNS
# ==================================================

datetime_columns = [
    "create_datetime",
    "begin_datetime",
    "recorded_restore_datetime"
]

for column in datetime_columns:

    values = (
        df[column].astype("string")
        .str.replace(r"(?i)a\.m\.", "AM", regex=True)
        .str.replace(r"(?i)p\.m\.", "PM", regex=True)
    )

    parsed = pd.to_datetime(
        values,
        format="mixed",
        errors="coerce"
    )

    df[f"{column}_invalid_flag"] = (
        df[column].notna()
        & parsed.isna()
    )

    df[column] = parsed

# ==================================================
# STEP 8: STANDARDIZE NUMERIC COLUMNS
# ==================================================

integer_columns = [
    "record_number",
    "calls",
    "customers",
    "unrestored_customers",
    "reported_customer_count",
    "source_row"
]

float_columns = [
    "duration_hours",
    "customer_hours",
    "rough_customer_hours"
]

for column in integer_columns:

    parsed = pd.to_numeric(
        df[column],
        errors="raise"
    )

    assert (parsed.dropna() % 1 == 0).all()

    df[column] = parsed.astype("Int64")

for column in float_columns:

    df[column] = pd.to_numeric(
        df[column],
        errors="raise"
    ).astype("Float64")

# ==================================================
# STEP 9: RECONSTRUCT REPORTING TIMESTAMPS
# ==================================================

df["inferred_reporting_datetime"] = (
    df["begin_datetime"]
    + pd.to_timedelta(
        df["duration_hours"].astype("float64"),
        unit="h"
    )
).dt.round("s")

df["filename_snapshot_datetime"] = pd.to_datetime(
    df["snapshot_id"],
    format="%Y-%m-%d_%H%M",
    errors="raise"
)

df["recorded_restore_gap_hours"] = (
    df["recorded_restore_datetime"]
    - df["inferred_reporting_datetime"]
).dt.total_seconds().div(3600).astype("Float64")

# ==================================================
# STEP 10: TIMESTAMP QUALITY FLAGS
# ==================================================

df["begin_after_create_flag"] = (
    df["begin_datetime"] > df["create_datetime"]
)

df["restore_before_begin_flag"] = (
    df["recorded_restore_datetime"]
    < df["begin_datetime"]
)

df["duration_mismatch_flag"] = (
    df["recorded_restore_gap_hours"].abs() > 1 / 60
)

df["filename_date_mismatch_flag"] = (
    df["filename_snapshot_datetime"].dt.normalize()
    != df["inferred_reporting_datetime"].dt.normalize()
)

df["reporting_time_verification_status"] = "inferred_unverified"

# ==================================================
# STEP 11: VALIDATION
# ==================================================

print("\n--- Datetime Quality Validation ---")

quality_flags = [
    "create_datetime_invalid_flag",
    "begin_datetime_invalid_flag",
    "recorded_restore_datetime_invalid_flag",
    "begin_after_create_flag",
    "restore_before_begin_flag",
    "duration_mismatch_flag",
    "filename_date_mismatch_flag"
]

for column in quality_flags:
    print(f"{column}: {df[column].sum():,}")

print("\n--- Inferred Reporting Times by Snapshot ---")

print(
    df.groupby("snapshot_id")[
        "inferred_reporting_datetime"
    ].agg(["min", "max"]).to_string()
)

print("\n--- Recorded Restore Gap Statistics ---")

print(
    df.groupby("snapshot_id")[
        "recorded_restore_gap_hours"
    ].describe().round(3).to_string()
)

print("\n--- Numeric Data Types ---")
print(df[integer_columns + float_columns].dtypes)

assert len(df) == 603
assert len(df.columns) == 34

assert df[datetime_columns].notna().all().all()
assert df["inferred_reporting_datetime"].notna().all()
assert (df["duration_hours"] >= 0).all()

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 12: CUSTOMER IMPACT VALIDATION
# ==================================================

df["calculated_rough_ch"] = (
    df["reported_customer_count"]
    * df["duration_hours"]
).astype("Float64")

df["rough_ch_difference"] = (
    df["rough_customer_hours"]
    - df["calculated_rough_ch"]
)

df["rough_ch_mismatch_flag"] = (
    df["rough_ch_difference"].abs() > 0.01
)

# ==================================================
# STEP 13: CUSTOMER IMPACT QUALITY FLAGS
# ==================================================

df["zero_customer_count_flag"] = (
    df["reported_customer_count"] == 0
)

df["customer_hours_missing_flag"] = (
    df["customer_hours"].isna()
)

df["zero_ch_positive_rough_ch_flag"] = (
    (df["customer_hours"] == 0)
    & (df["rough_customer_hours"] > 0)
)

df["ch_above_rough_ch_flag"] = (
    df["customer_hours"]
    - df["rough_customer_hours"] > 0.01
)

# ==================================================
# STEP 14: VALIDATION
# ==================================================

print("\n--- Customer Impact Quality Validation ---")

impact_flags = [
    "rough_ch_mismatch_flag",
    "zero_customer_count_flag",
    "customer_hours_missing_flag",
    "zero_ch_positive_rough_ch_flag",
    "ch_above_rough_ch_flag"
]

for column in impact_flags:
    print(f"{column}: {df[column].sum():,}")

print("\n--- Customer Impact Flags by Snapshot ---")

print(
    df.groupby("snapshot_id")[impact_flags]
    .sum()
    .to_string()
)

print("\n--- Customer Hours Comparison ---")

print(
    df[[
        "customer_hours",
        "rough_customer_hours",
        "calculated_rough_ch",
        "rough_ch_difference"
    ]].describe().round(3).to_string()
)

impact_columns = [
    "reported_customer_count",
    "duration_hours",
    "calls",
    "customer_hours",
    "rough_customer_hours"
]

assert df[impact_columns].notna().all().all()
assert (df[impact_columns] >= 0).all().all()

assert df["rough_ch_mismatch_flag"].sum() == 0
assert df["zero_customer_count_flag"].sum() == 3
assert df["zero_ch_positive_rough_ch_flag"].sum() == 542

assert len(df) == 603
assert len(df.columns) == 41

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 15: GENERATE PRIMARY KEYS
# ==================================================

df["active_event_record_id"] = (
    "ACT-"
    + df["snapshot_id"]
    + "-"
    + df["source_row"].astype("string").str.zfill(5)
)

# Move primary key to first column
primary_key = df.pop("active_event_record_id")

df.insert(
    0,
    "active_event_record_id",
    primary_key
)

df = df.reset_index(drop=True)

# ==================================================
# STEP 16: FINAL VALIDATION
# ==================================================

assert len(df) == 603
assert len(df.columns) == 42

assert df["active_event_record_id"].is_unique
assert df["active_event_record_id"].notna().all()

assert not df.duplicated([
    "snapshot_id",
    "incident_id"
]).any()

assert not df.duplicated([
    "source_file",
    "source_sheet",
    "source_row"
]).any()

print("\n--- Final Active Event Validation ---")

print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")

print(
    f"Unique primary keys: "
    f"{df['active_event_record_id'].nunique():,}"
)

print(
    f"Distinct incidents: "
    f"{df['incident_id'].nunique():,}"
)

print(
    f"Total snapshots: "
    f"{df['snapshot_id'].nunique()}"
)

print("\n--- Final Schema ---")
print(df.dtypes.to_string())

# ==================================================
# STEP 17: SAVE CLEANED_DIR TABLE
# ==================================================

output_path = CLEANED_DIR / "active_events.parquet"

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

print("\n--- Cleaned Active Events Summary ---")

print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
