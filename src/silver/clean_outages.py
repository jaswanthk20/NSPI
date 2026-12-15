
from pathlib import Path
import pandas as pd

# ==================================================
# PROJECT PATHS
# ==================================================

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"
SILVER_DIR = ROOT_DIR / "data" / "silver"

# Load Bronze dataset
df = pd.read_parquet(BRONZE_DIR / "bronze_outages.parquet")

original_count = len(df)

# ==================================================
# STEP 1: STANDARDIZE MISSING VALUES
# ==================================================

missing_columns = [
    "Source",
    "Feeder",
    "Feeder Sec"
]

for column in missing_columns:

    values = df[column].str.strip()

    df[column] = values.mask(
        values.str.lower().isin(["", "null"]),
        pd.NA
    )

# Validate missing values
print("\n--- Missing Value Validation ---")
print(df[missing_columns].isna().sum())

print(f"\nOriginal records: {original_count:,}")
print(f"Current records: {len(df):,}")

assert len(df) == original_count

print("Validation: PASSED")

# ==================================================
# STEP 2: STANDARDIZE COLUMN NAMES
# ==================================================

column_mapping = {
    "Index": "incident_id",
    "Territory": "territory",
    "Depot": "depot",
    "Source": "source",
    "Feeder": "feeder",
    "Feeder Sec": "feeder_section",
    "CI": "customer_interruptions",
    "CH": "customer_hours",
    "Duration (Hrs)": "duration_hours",
    "Begin Date & Time": "begin_datetime",
    "Restore Date & Time": "restore_datetime",
    "Pcause": "problem_cause",
    "Pdevice": "problem_device",
    "CEA": "cea"
}

df = df.rename(
    columns=column_mapping,
    errors="raise"
)

# Validate column names
assert df.columns.is_unique
assert len(df.columns) == 17
assert len(df) == original_count

print("\n--- Standardized Columns ---")

for column in df.columns:
    print(column)

print("\nValidation: PASSED")

# ==================================================
# STEP 3: STANDARDIZE DATA TYPES
# ==================================================

# Integer columns
integer_columns = [
    "customer_interruptions",
    "source_row"
]

for column in integer_columns:

    df[column] = pd.to_numeric(
        df[column],
        errors="raise"
    ).astype("Int64")

# Decimal columns
decimal_columns = [
    "customer_hours",
    "duration_hours"
]

for column in decimal_columns:

    df[column] = pd.to_numeric(
        df[column],
        errors="raise"
    ).astype("Float64")

# Datetime columns
datetime_columns = [
    "begin_datetime",
    "restore_datetime"
]

# Convert timestamps and identify invalid values
print("\n--- Timestamp Validation ---")

for column in datetime_columns:

    parsed = pd.to_datetime(
        df[column],
        format="ISO8601",
        errors="coerce"
    )

    # Flag invalid timestamps before conversion
    df[f"{column}_invalid"] = (
        parsed.isna() & df[column].notna()
    )

    # Assign converted timestamps
    df[column] = parsed

    print(
        f"{column} invalid timestamps: "
        f"{df[f'{column}_invalid'].sum()}"
    )

# Boolean columns
boolean_columns = [
    "begin_datetime_invalid",
    "restore_datetime_invalid"
]

# String columns
string_columns = [
    column for column in df.columns
    if column not in (
        integer_columns
        + decimal_columns
        + datetime_columns
        + boolean_columns
    )
]

for column in string_columns:

    df[column] = df[column].astype("string").str.strip()

# Validate data types
print("\n--- Data Type Validation ---")
print(df.dtypes)

assert len(df) == original_count
assert df.columns.is_unique
assert len(df.columns) == 19

print("\nValidation: PASSED")

# ==================================================
# TRANSFORMATION SUMMARY
# ==================================================

print("\n--- Transformation Summary ---")

print(f"Original records: {original_count:,}")
print(f"Current records: {len(df):,}")
print(f"Records removed: {original_count - len(df):,}")
print(f"Total columns: {len(df.columns)}")

print(
    "Invalid begin timestamps:",
    df["begin_datetime_invalid"].sum()
)

print(
    "Invalid restore timestamps:",
    df["restore_datetime_invalid"].sum()
)

print("\nOverall Validation: PASSED")


# ==================================================
# STEP 4: NUMERICAL DATA QUALITY ASSESSMENT
# ==================================================

numeric_columns = [
    "customer_interruptions",
    "customer_hours",
    "duration_hours"
]

results = []

for column in numeric_columns:

    results.append({
        "column": column,
        "missing": df[column].isna().sum(),
        "negative": (df[column] < 0).sum(),
        "zero": (df[column] == 0).sum(),
        "minimum": df[column].min(),
        "maximum": df[column].max(),
        "mean": df[column].mean(),
        "median": df[column].median()
    })

numeric_profile = pd.DataFrame(results)

print("\n--- Numerical Data Quality Assessment ---")
print(numeric_profile.round(3).to_string(index=False))


# ==================================================
# STEP 5: INVESTIGATE NUMERICAL ANOMALIES
# ==================================================

inspection_columns = [
    "source_row",
    "incident_id",
    "customer_interruptions",
    "customer_hours",
    "duration_hours",
    "begin_datetime",
    "restore_datetime",
    "cea"
]

conditions = {
    "Zero CI": df["customer_interruptions"] == 0,

    "Zero CH with positive CI and duration": (
        (df["customer_hours"] == 0)
        & (df["customer_interruptions"] > 0)
        & (df["duration_hours"] > 0)
    ),

    "Zero duration with positive CH": (
        (df["duration_hours"] == 0)
        & (df["customer_hours"] > 0)
    ),

    "Duration exceeding 30 days": (
        df["duration_hours"] > 720
    )
}

for name, condition in conditions.items():

    records = df.loc[condition, inspection_columns]

    print(f"\n--- {name} ---")
    print(f"Total records: {len(records):,}")
    print(records.head(5).to_string(index=False))

# Inspect longest recorded outages
print("\n--- Top 5 Longest Outage Records ---")

print(
    df.nlargest(5, "duration_hours")[inspection_columns]
    .to_string(index=False)
)


# ==================================================
# STEP 6: DURATION CONSISTENCY ASSESSMENT
# ==================================================

# Calculate elapsed time using timestamps
calculated_duration = (
    df["restore_datetime"] - df["begin_datetime"]
).dt.total_seconds() / 3600

# Calculate absolute difference in minutes
difference_minutes = (
    calculated_duration - df["duration_hours"]
).abs() * 60

# Identify records with valid timestamps
valid_timestamps = calculated_duration.notna()

# Identify differences exceeding one minute
mismatch = valid_timestamps & (
    difference_minutes > 60 / 60 + 0.000001
)

print("\n--- Duration Consistency Assessment ---")

print(f"Total records: {len(df):,}")

print(
    f"Valid timestamp pairs: "
    f"{valid_timestamps.sum():,}"
)

print(
    f"Missing timestamp pairs: "
    f"{(~valid_timestamps).sum():,}"
)

print(
    f"Negative calculated durations: "
    f"{(calculated_duration < 0).sum():,}"
)

print(
    f"Duration differences exceeding 1 minute: "
    f"{mismatch.sum():,}"
)

print(
    f"Matching durations within tolerance: "
    f"{(valid_timestamps & ~mismatch).sum():,}"
)

# Inspect inconsistent records
comparison = df.loc[mismatch, [
    "source_row",
    "incident_id",
    "begin_datetime",
    "restore_datetime",
    "duration_hours"
]].copy()

comparison["calculated_duration_hours"] = calculated_duration
comparison["difference_minutes"] = difference_minutes

print("\n--- Top 10 Duration Differences ---")

print(
    comparison.nlargest(10, "difference_minutes")
    .round({
    "duration_hours": 3,
    "calculated_duration_hours": 3,
    "difference_minutes": 3
})
    .to_string(index=False)
)


# ==================================================
# STEP 7: DURATION DATA QUALITY FLAGS
# ==================================================

# Preserve calculated duration
df["calculated_duration_hours"] = (
    calculated_duration.astype("Float64")
)

# Preserve absolute difference in minutes
df["duration_difference_minutes"] = (
    difference_minutes.astype("Float64")
)

# Flag inconsistent durations
df["duration_mismatch_flag"] = mismatch.astype("boolean")

# Missing timestamps cannot be evaluated
df.loc[
    ~valid_timestamps,
    "duration_mismatch_flag"
] = pd.NA

# Validate new columns
print("\n--- Duration Quality Flags ---")

print(
    df["duration_mismatch_flag"]
    .value_counts(dropna=False)
)

assert len(df) == original_count

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")

print("Validation: PASSED")


# ==================================================
# STEP 8: NUMERICAL DATA QUALITY FLAGS
# ==================================================

df["zero_ci_flag"] = (
    df["customer_interruptions"] == 0
)

df["zero_ch_inconsistent_flag"] = (
    (df["customer_hours"] == 0)
    & (df["customer_interruptions"] > 0)
    & (df["duration_hours"] > 0)
)

df["zero_duration_inconsistent_flag"] = (
    (df["duration_hours"] == 0)
    & (df["customer_hours"] > 0)
)

df["extreme_duration_flag"] = (
    df["duration_hours"] > 720
)

# Validate quality flags
quality_flags = [
    "zero_ci_flag",
    "zero_ch_inconsistent_flag",
    "zero_duration_inconsistent_flag",
    "extreme_duration_flag"
]

print("\n--- Numerical Quality Flags ---")

for column in quality_flags:
    print(f"{column}: {df[column].sum():,}")

assert len(df) == original_count

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")

print("Validation: PASSED")


# ==================================================
# STEP 9: EXACT DUPLICATE HANDLING
# ==================================================

# Load original Bronze records
bronze = pd.read_parquet(
    BRONZE_DIR / "bronze_outages.parquet"
)

# Exclude source lineage from duplicate comparison
lineage_columns = [
    "source_file",
    "source_sheet",
    "source_row"
]

business_columns = [
    column for column in bronze.columns
    if column not in lineage_columns
]

# Identify redundant exact duplicates
duplicate_flags = bronze.duplicated(
    subset=business_columns,
    keep="first"
)

# Map duplicate flags using original source rows
duplicate_lookup = pd.Series(
    duplicate_flags.to_numpy(),
    index=bronze["source_row"]
)

df["exact_duplicate_flag"] = (
    df["source_row"]
    .map(duplicate_lookup)
    .astype("boolean")
)

# Validate
print("\n--- Exact Duplicate Assessment ---")

print(
    f"Exact duplicate rows: "
    f"{df['exact_duplicate_flag'].sum():,}"
)

print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")

assert len(df) == original_count
assert df["exact_duplicate_flag"].notna().all()

print("Validation: PASSED")


# ==================================================
# STEP 10: GENERATE PRIMARY KEY
# ==================================================

df["outage_record_id"] = (
    "OUT-HIST-" + df["source_row"].astype("string").str.zfill(6)
)

# Move primary key to the first column
columns = ["outage_record_id"] + [
    column for column in df.columns
    if column != "outage_record_id"
]

df = df[columns]

# Validate primary key
assert df["outage_record_id"].is_unique
assert df["outage_record_id"].notna().all()
assert len(df) == original_count

print("\n--- Primary Key Validation ---")

print(f"Total records: {len(df):,}")
print(f"Unique primary keys: {df['outage_record_id'].nunique():,}")
print(f"Missing primary keys: {df['outage_record_id'].isna().sum()}")
print(f"Total columns: {len(df.columns)}")

print("\n--- Sample Primary Keys ---")

print(
    df[["outage_record_id", "incident_id", "source_row"]]
    .head(5)
    .to_string(index=False)
)

print("\nValidation: PASSED")


# ==================================================
# STEP 11: SAVE SILVER TABLE
# ==================================================

SILVER_DIR.mkdir(parents=True, exist_ok=True)

output_path = SILVER_DIR / "silver_outages.parquet"

# Save the cleaned dataset
df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

# Read the saved file for validation
saved_df = pd.read_parquet(output_path)

# Verify that saved data matches transformed data
pd.testing.assert_frame_equal(saved_df, df)

print("\n--- Silver Table Validation ---")
print(f"Table: silver_outages")
print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")
print(f"Saved to: {output_path}")

print("\nSilver Table Validation: PASSED")
