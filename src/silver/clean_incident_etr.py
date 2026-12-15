
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"
SILVER_DIR = ROOT_DIR / "data" / "silver"

df = pd.read_parquet(
    BRONZE_DIR / "bronze_incident_etr.parquet"
)

original_count = len(df)

# ==================================================
# STEP 1: REMOVE REPEATED HEADERS
# ==================================================

header_rows = (
    df["Incident"].str.strip().eq("Incident")
    & df["ETR"].str.strip().eq("ETR")
)

df = df.loc[~header_rows].copy()

print("\n--- Repeated Header Assessment ---")
print(f"Original records: {original_count:,}")
print(f"Headers removed: {header_rows.sum():,}")
print(f"Remaining records: {len(df):,}")

# ==================================================
# STEP 2: STANDARDIZE COLUMN NAMES
# ==================================================

df = df.rename(columns={
    "Incident": "incident_id",
    "ETR": "etr_datetime"
}, errors="raise")

df["incident_id"] = (
    df["incident_id"].astype("string").str.strip()
)

# ==================================================
# STEP 3: CLEAN ETR TIMESTAMPS
# ==================================================

values = df["etr_datetime"].astype("string").str.strip()

# Identify missing ETR values
df["etr_missing_flag"] = (
    values.isna()
    | values.str.lower().isin(["", "null"])
)

# Convert to datetime
parsed = pd.to_datetime(
    values.mask(df["etr_missing_flag"]),
    format="ISO8601",
    errors="coerce"
)

# Identify invalid timestamps
df["etr_invalid_flag"] = (
    parsed.isna() & ~df["etr_missing_flag"]
)

df["etr_datetime"] = parsed

# ==================================================
# VALIDATION
# ==================================================

print("\n--- ETR Cleaning Validation ---")
print(f"Total records: {len(df):,}")
print(f"Missing ETR: {df['etr_missing_flag'].sum():,}")
print(f"Invalid ETR: {df['etr_invalid_flag'].sum():,}")
print(f"Parseable ETR: {df['etr_datetime'].notna().sum():,}")
print(f"Total columns: {len(df.columns)}")

assert len(df) == original_count - header_rows.sum()

assert (
    df["etr_missing_flag"].sum()
    + df["etr_invalid_flag"].sum()
    + df["etr_datetime"].notna().sum()
    == len(df)
)

print("Validation: PASSED")


# ==================================================
# STEP 4: CLASSIFY INCIDENT IDS
# ==================================================

standard_id = df["incident_id"].str.fullmatch(
    r"INC\s+\d+", na=False
)

suffixed_id = df["incident_id"].str.fullmatch(
    r"INC\s+\d+-\d+", na=False
)

df["incident_id_type"] = "nonstandard"

df.loc[standard_id, "incident_id_type"] = "standard"
df.loc[suffixed_id, "incident_id_type"] = "suffixed"

df["incident_id_type"] = (
    df["incident_id_type"].astype("string")
)

# ==================================================
# STEP 5: ETR DATE QUALITY FLAGS
# ==================================================

df["etr_before_2016_flag"] = (
    df["etr_datetime"] < pd.Timestamp("2016-01-01")
)

df["etr_after_2025_flag"] = (
    df["etr_datetime"] >= pd.Timestamp("2026-01-01")
)

df["etr_placeholder_suspected_flag"] = (
    df["etr_datetime"].dt.normalize()
    == pd.Timestamp("2000-12-31")
)

# ==================================================
# VALIDATION
# ==================================================

print("\n--- Incident ID Classification ---")
print(df["incident_id_type"].value_counts())

print("\n--- ETR Date Quality Flags ---")

flags = [
    "etr_before_2016_flag",
    "etr_after_2025_flag",
    "etr_placeholder_suspected_flag"
]

for column in flags:
    print(f"{column}: {df[column].sum():,}")

assert len(df) == original_count - header_rows.sum()

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 6: REPEATED ETR ASSESSMENT
# ==================================================

# Investigate remaining historical date anomalies
other_early_dates = df[
    df["etr_before_2016_flag"]
    & ~df["etr_placeholder_suspected_flag"]
]

print("\n--- Other Pre-2016 ETRs ---")

print(
    other_early_dates[[
        "source_row",
        "incident_id",
        "etr_datetime"
    ]].to_string(index=False)
)

# Identify incidents with multiple records
repeated = df[
    df["incident_id"].duplicated(keep=False)
]

# Summarize ETR records by incident
etr_summary = repeated.groupby("incident_id").agg(
    total_records=("etr_record_count", "size")
) if False else repeated.groupby("incident_id").agg(
    total_records=("incident_id", "size"),
    parseable_etrs=("etr_datetime", "count"),
    distinct_etrs=("etr_datetime", "nunique"),
    missing_etrs=("etr_missing_flag", "sum"),
    invalid_etrs=("etr_invalid_flag", "sum")
)

print("\n--- Repeated ETR Assessment ---")

print(f"Repeated incident IDs: {len(etr_summary):,}")
print(f"Associated records: {len(repeated):,}")

print(etr_summary.to_string())

print("\n--- Conflicting ETR Assessment ---")

print(
    "Incidents with multiple distinct timestamps:",
    (etr_summary["distinct_etrs"] > 1).sum()
)

print(
    "Incidents with missing and parseable ETRs:",
    (
        (etr_summary["missing_etrs"] > 0)
        & (etr_summary["parseable_etrs"] > 0)
    ).sum()
)


# ==================================================
# STEP 7: REPEATED ETR QUALITY FLAGS
# ==================================================

# Number of records associated with each incident
df["etr_record_count"] = (
    df.groupby("incident_id")["incident_id"]
    .transform("size")
    .astype("Int64")
)

# Number of distinct parseable ETR timestamps
df["distinct_etr_count"] = (
    df.groupby("incident_id")["etr_datetime"]
    .transform("nunique")
    .astype("Int64")
)

# Flag incidents with multiple records
df["repeated_incident_flag"] = (
    df["etr_record_count"] > 1
)

# Flag incidents with multiple distinct timestamps
df["multiple_etr_flag"] = (
    df["distinct_etr_count"] > 1
)

# Validation
print("\n--- Repeated ETR Quality Flags ---")

print(
    "Records with repeated incident IDs:",
    df["repeated_incident_flag"].sum()
)

print(
    "Incidents with multiple distinct ETRs:",
    df.loc[df["multiple_etr_flag"], "incident_id"].nunique()
)

print(
    "Suspected placeholder timestamps:",
    df["etr_placeholder_suspected_flag"].sum()
)

assert len(df) == original_count - header_rows.sum()

print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 8: GENERATE PRIMARY KEY
# ==================================================

df["source_row"] = df["source_row"].astype("Int64")

df["etr_record_id"] = (
    "ETR-HIST-" 
    + df["source_row"].astype("string").str.zfill(6)
)

# Move primary key to first column
columns = ["etr_record_id"] + [
    column for column in df.columns
    if column != "etr_record_id"
]

df = df[columns]

# Validate primary key
assert df["etr_record_id"].is_unique
assert df["etr_record_id"].notna().all()

print("\n--- Primary Key Validation ---")
print(f"Total records: {len(df):,}")
print(f"Unique primary keys: {df['etr_record_id'].nunique():,}")
print(f"Missing primary keys: {df['etr_record_id'].isna().sum()}")

# ==================================================
# STEP 9: SAVE SILVER TABLE
# ==================================================

SILVER_DIR.mkdir(parents=True, exist_ok=True)

output_path = SILVER_DIR / "silver_incident_etr.parquet"

df = df.reset_index(drop=True)

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

# Read and validate saved table
saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

assert len(saved_df) == original_count - header_rows.sum()

print("\n--- Silver ETR Table Validation ---")
print("Table: silver_incident_etr")
print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")
print(f"Saved to: {output_path}")

print("\nSilver Table Validation: PASSED")
