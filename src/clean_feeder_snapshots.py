
from pathlib import Path
import pandas as pd
from _read_inputs import read_input, prepare_directories

prepare_directories()

ROOT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = ROOT_DIR / "data" / "cleaned"

df = read_input("feeder_matrix")

original_count = len(df)

# ==================================================
# STEP 1: STANDARDIZE COLUMN NAMES
# ==================================================

column_mapping = {
    "Source": "source_code",
    "Segment": "segment_code",
    "Depot": "depot",
    "Region": "region",
    "Recommended ETR Classification": "etr_classification",
    "Class": "feeder_class",
    "Customers": "customers",
    "Depot__2": "depot_secondary",
    "Unnamed_Column": "auxiliary_code"
}

df = df.rename(columns=column_mapping, errors="raise")

# ==================================================
# STEP 2: STANDARDIZE MISSING VALUES
# ==================================================

for column in column_mapping.values():

    values = df[column].astype("string").str.strip()

    df[column] = values.mask(
        values.str.lower().isin(["", "null"]),
        pd.NA
    )

# ==================================================
# STEP 3: IDENTIFY SOURCE SNAPSHOTS
# ==================================================

snapshot_mapping = {
    "Events by ETR 2025.12.04 1600 All Events.xlsx":
        "2025-12-04_1600",

    "Events by ETR 2025.12.04 1700 All Events.xlsx":
        "2025-12-04_1700",

    "2026-003 Events by ETR 2026-01-18 0900.xlsx":
        "2026-01-18_0900",

    "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx":
        "2026-01-19_REV5"
}

df["snapshot_id"] = (
    df["source_file"]
    .map(snapshot_mapping)
    .astype("string")
)

df["snapshot_date"] = pd.to_datetime(
    df["snapshot_id"].str[:10],
    format="%Y-%m-%d",
    errors="raise"
)

# ==================================================
# STEP 4: STANDARDIZE NETWORK IDENTIFIERS
# ==================================================

reference_mask = df["source_sheet"].eq(
    "Feeder ETR Matrix"
)

df["snapshot_type"] = "storm_strategy_matrix"

df.loc[
    reference_mask,
    "snapshot_type"
] = "reference_matrix"

df["network_code"] = (
    df["source_code"]
    .where(reference_mask, df["segment_code"])
    .str.upper()
)

# ==================================================
# STEP 5: VALIDATION
# ==================================================

print("\n--- Snapshot Distribution ---")
print(df["snapshot_id"].value_counts())

print("\n--- Snapshot Type Distribution ---")
print(df["snapshot_type"].value_counts())

print("\n--- Missing Value Validation ---")
print(df.isna().sum())

print("\n--- Network Identifier Validation ---")

print(
    f"Missing network codes: "
    f"{df['network_code'].isna().sum()}"
)

print(
    f"Duplicate snapshot-network pairs: "
    f"{df.duplicated(['snapshot_id', 'network_code']).sum()}"
)

assert len(df) == original_count
assert df["snapshot_id"].notna().all()
assert df["network_code"].notna().all()

assert not df.duplicated(
    ["snapshot_id", "network_code"]
).any()

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 6: STANDARDIZE CUSTOMER COUNTS
# ==================================================

customers_parsed = pd.to_numeric(
    df["customers"],
    errors="coerce"
)

df["customers_invalid_flag"] = (
    df["customers"].notna()
    & customers_parsed.isna()
)

assert (customers_parsed.dropna() % 1 == 0).all()

df["customers"] = customers_parsed.astype("Int64")

df["customers_missing_flag"] = df["customers"].isna()

df["customers_zero_flag"] = (
    df["customers"].eq(0).fillna(False)
)

df["customers_negative_flag"] = (
    df["customers"].lt(0).fillna(False)
)

# ==================================================
# STEP 7: STANDARDIZE CLASSIFICATIONS
# ==================================================

classification_mapping = {
    "City Center": "City Centre"
}

for column in ["etr_classification", "feeder_class"]:

    df[column] = df[column].replace(
        classification_mapping
    )

df["classification_missing_flag"] = (
    df["etr_classification"].isna()
    | df["feeder_class"].isna()
)

# ==================================================
# STEP 8: NETWORK QUALITY FLAGS
# ==================================================

df["combined_network_code_flag"] = (
    df["network_code"].str.contains(";", regex=False)
)

df["repeated_hyphen_flag"] = (
    df["network_code"].str.contains("--", regex=False)
)

df["depot_disagreement_flag"] = (
    df["depot_secondary"].notna()
    & df["depot"].ne(df["depot_secondary"]).fillna(False)
)

df["auxiliary_code_present_flag"] = (
    df["auxiliary_code"].notna()
)

# ==================================================
# STEP 9: VALIDATION
# ==================================================

quality_flags = [
    "customers_invalid_flag",
    "customers_missing_flag",
    "customers_zero_flag",
    "customers_negative_flag",
    "classification_missing_flag",
    "combined_network_code_flag",
    "repeated_hyphen_flag",
    "depot_disagreement_flag",
    "auxiliary_code_present_flag"
]

print("\n--- Feeder Data Quality Flags ---")

for column in quality_flags:
    print(f"{column}: {df[column].sum()}")

print("\n--- Standardized ETR Classifications ---")
print(df["etr_classification"].value_counts(dropna=False))

print("\n--- Standardized Feeder Classes ---")
print(df["feeder_class"].value_counts(dropna=False))

print("\n--- Customer Count Statistics by Snapshot ---")

print(
    df.groupby("snapshot_id")["customers"]
    .describe()
    .round(2)
    .to_string()
)

assert len(df) == original_count
assert len(df.columns) == 25

assert df["customers_invalid_flag"].sum() == 0
assert df["customers_negative_flag"].sum() == 0

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 10: GENERATE PRIMARY KEY
# ==================================================

df["source_row"] = df["source_row"].astype("Int64")

df["feeder_snapshot_id"] = (
    "FDR-"
    + df["snapshot_id"]
    + "-"
    + df["source_row"].astype("string").str.zfill(4)
)

# Move primary key to first column
columns = ["feeder_snapshot_id"] + [
    column for column in df.columns
    if column != "feeder_snapshot_id"
]

df = df[columns].reset_index(drop=True)

assert df["feeder_snapshot_id"].is_unique
assert df["feeder_snapshot_id"].notna().all()

# ==================================================
# STEP 11: SAVE CLEANED_DIR TABLE
# ==================================================

CLEANED_DIR.mkdir(parents=True, exist_ok=True)

output_path = (
    CLEANED_DIR / "feeder_snapshots.parquet"
)

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

# Validate saved table
saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

assert len(saved_df) == original_count
assert len(saved_df.columns) == 26

assert not saved_df.duplicated(
    ["snapshot_id", "network_code"]
).any()

print("\n--- Cleaned Feeder Snapshot Validation ---")

print(f"Total records: {len(saved_df):,}")
print(f"Total columns: {len(saved_df.columns)}")
print(f"Unique primary keys: {saved_df['feeder_snapshot_id'].nunique():,}")
print(f"Distinct network codes: {saved_df['network_code'].nunique()}")
print(f"Total snapshots: {saved_df['snapshot_id'].nunique()}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")

print("\n--- Primary Key Samples ---")

print(
    saved_df[[
        "feeder_snapshot_id",
        "snapshot_id",
        "network_code"
    ]].head(5).to_string(index=False)
)

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
