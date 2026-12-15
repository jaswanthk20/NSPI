
from pathlib import Path
import pandas as pd
from _read_inputs import read_input, prepare_directories

prepare_directories()

ROOT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = ROOT_DIR / "data" / "cleaned"

df = read_input("infoview_export")

# ==================================================
# STEP 1: STANDARDIZE COLUMN NAMES
# ==================================================

column_mapping = {
    "Incident #": "incident_id",
    "Region": "region",
    "Depot": "depot",
    "Subregion": "subregion",
    "Feeder": "feeder",
    "FeederSectionId": "feeder_section",
    "Facility ID": "facility_id",
    "Device": "device",
    "Status": "outage_status",
    "Begin Time": "begin_datetime",
    "First Call": "first_call_datetime",
    "ETR": "etr_datetime",
    "En/Ons": "en_ons",
    "Dur-Hrs": "duration_hours",
    "Org Cst": "original_customers",
    "Curr Cst": "current_customers",
    "Rest tm": "remaining_time_hours",
    "Crew": "crew",
    "IVR_Cause_code": "ivr_cause_code",
    "Trouble Codes": "trouble_codes",
    "BN": "bn",
    "Device_Cause_Code": "device_cause_code",
    "Protection_Operated": "protection_operated",
    "Distribution_Device_Failure": "distribution_device_failure",
    "Weather_Resolution_Field": "weather_resolution_field",
    "Dispatcher_Notes": "dispatcher_notes",
    "Service_Hub_Fields_Notes": "service_hub_fields_notes",
    "Supplemental_Notes": "supplemental_notes",
    "Crit": "crit",
    "Typ": "typ",
    "Calls": "calls",
    "Civic Address": "civic_address",
    "City": "city",
    "Con": "con",
    "Not": "not",
    "F": "f",
    "P": "p"
}

df = df.rename(
    columns=column_mapping,
    errors="raise"
)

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
# STEP 3: VALIDATE INCIDENT IDENTIFIERS
# ==================================================

valid_ids = df["incident_id"].str.fullmatch(
    r"INC\s+\d+(?:-\d+)?",
    na=False
)

assert len(df) == 45
assert len(df.columns) == 40

assert valid_ids.all()
assert df["incident_id"].is_unique
assert df["incident_id"].notna().all()

print("\n--- Infoview Record Validation ---")

print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print(f"Standard incident IDs: {valid_ids.sum()}")
print(f"Unique incident IDs: {df['incident_id'].nunique()}")

# ==================================================
# STEP 4: MISSING VALUE ASSESSMENT
# ==================================================

print("\n--- Missing Values ---")
print(df.isna().sum().to_string())

# ==================================================
# STEP 5: OPERATIONAL ATTRIBUTE PROFILING
# ==================================================

profile_columns = [
    "region",
    "depot",
    "subregion",
    "device",
    "outage_status",
    "en_ons",
    "crew",
    "ivr_cause_code",
    "device_cause_code",
    "protection_operated",
    "distribution_device_failure",
    "weather_resolution_field",
    "crit",
    "typ",
    "con",
    "not",
    "f",
    "p"
]

for column in profile_columns:

    print(f"\n--- {column} ---")

    print(
        df[column]
        .value_counts(dropna=False)
        .to_string()
    )

print("\nValidation: PASSED")


# ==================================================
# STEP 6: STANDARDIZE DATETIME COLUMNS
# ==================================================

datetime_columns = [
    "begin_datetime",
    "first_call_datetime",
    "etr_datetime"
]

for column in datetime_columns:

    parsed = pd.to_datetime(
        df[column],
        format="mixed",
        errors="coerce"
    )

    df[f"{column}_invalid_flag"] = (
        df[column].notna()
        & parsed.isna()
    )

    df[column] = parsed

# ==================================================
# STEP 7: STANDARDIZE NUMERIC COLUMNS
# ==================================================

integer_columns = [
    "original_customers",
    "current_customers",
    "calls",
    "source_row"
]

float_columns = [
    "duration_hours",
    "remaining_time_hours"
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
# STEP 8: RECONSTRUCT REPORTING TIMESTAMPS
# ==================================================

df["inferred_reporting_from_duration"] = (
    df["begin_datetime"]
    + pd.to_timedelta(
        df["duration_hours"].astype("float64"),
        unit="h"
    )
).dt.round("s")

df["inferred_reporting_from_etr"] = (
    df["etr_datetime"]
    - pd.to_timedelta(
        df["remaining_time_hours"].astype("float64"),
        unit="h"
    )
).dt.round("s")

df["reporting_time_difference_seconds"] = (
    df["inferred_reporting_from_duration"]
    - df["inferred_reporting_from_etr"]
).dt.total_seconds().astype("Float64")

# ==================================================
# STEP 9: TIMESTAMP QUALITY FLAGS
# ==================================================

df["reporting_time_mismatch_flag"] = (
    df["reporting_time_difference_seconds"].abs() > 60
)

df["etr_before_begin_flag"] = (
    df["etr_datetime"] < df["begin_datetime"]
)

df["negative_duration_flag"] = (
    df["duration_hours"] < 0
)

df["negative_remaining_time_flag"] = (
    df["remaining_time_hours"] < 0
)

df["reporting_time_verification_status"] = (
    "inferred_unverified"
)

# ==================================================
# STEP 10: VALIDATION
# ==================================================

print("\n--- Timestamp Quality Validation ---")

quality_flags = [
    "begin_datetime_invalid_flag",
    "first_call_datetime_invalid_flag",
    "etr_datetime_invalid_flag",
    "reporting_time_mismatch_flag",
    "etr_before_begin_flag",
    "negative_duration_flag",
    "negative_remaining_time_flag"
]

for column in quality_flags:
    print(f"{column}: {df[column].sum():,}")

print("\n--- Inferred Reporting from Duration ---")

print(
    df["inferred_reporting_from_duration"]
    .dt.round("min")
    .value_counts()
    .to_string()
)

print("\n--- Inferred Reporting from ETR ---")

print(
    df["inferred_reporting_from_etr"]
    .dt.round("min")
    .value_counts()
    .to_string()
)

print("\n--- Reporting Time Difference (Seconds) ---")

print(
    df["reporting_time_difference_seconds"]
    .describe()
    .round(3)
    .to_string()
)

print("\n--- Numeric Statistics ---")

print(
    df[integer_columns + float_columns]
    .describe()
    .round(3)
    .to_string()
)

print("\n--- Numeric Data Types ---")
print(df[integer_columns + float_columns].dtypes)

assert len(df) == 45
assert len(df.columns) == 51

assert df[datetime_columns].notna().all().all()
assert df["reporting_time_mismatch_flag"].sum() == 0

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 11: CREW AND STATUS INDICATORS
# ==================================================

df["crew_present_flag"] = df["crew"].notna()

df["unassigned_status_flag"] = (
    df["outage_status"].eq("Unassigned")
)

df["crew_present_unassigned_flag"] = (
    df["crew_present_flag"]
    & df["unassigned_status_flag"]
)

df["crew_missing_nonunassigned_flag"] = (
    ~df["crew_present_flag"]
    & ~df["unassigned_status_flag"]
)

df["facility_id_missing_flag"] = (
    df["facility_id"].isna()
)

df["device_cause_unknown_flag"] = (
    df["device_cause_code"]
    .str.lower()
    .eq("unknown")
)

# ==================================================
# STEP 12: CUSTOMER RESTORATION INDICATORS
# ==================================================

df["customer_count_difference"] = (
    df["original_customers"]
    - df["current_customers"]
)

df["current_exceeds_original_flag"] = (
    df["current_customers"]
    > df["original_customers"]
)

df["customer_count_reduced_flag"] = (
    df["current_customers"]
    < df["original_customers"]
)

df["zero_current_customers_flag"] = (
    df["current_customers"] == 0
)

df["rough_customer_hours"] = (
    df["current_customers"]
    * df["duration_hours"]
).astype("Float64")

# ==================================================
# STEP 13: OPERATIONAL NOTES AVAILABILITY
# ==================================================

notes_columns = [
    "dispatcher_notes",
    "service_hub_fields_notes",
    "supplemental_notes",
    "not"
]

df["operational_notes_present_flag"] = (
    df[notes_columns].notna().any(axis=1)
)

# ==================================================
# STEP 14: OPERATIONAL QUALITY VALIDATION
# ==================================================

quality_flags = [
    "crew_present_flag",
    "unassigned_status_flag",
    "crew_present_unassigned_flag",
    "crew_missing_nonunassigned_flag",
    "facility_id_missing_flag",
    "device_cause_unknown_flag",
    "current_exceeds_original_flag",
    "customer_count_reduced_flag",
    "zero_current_customers_flag",
    "operational_notes_present_flag"
]

print("\n--- Operational Quality Indicators ---")

for column in quality_flags:
    print(f"{column}: {df[column].sum():,}")

print("\n--- Crew Availability by Outage Status ---")

print(
    pd.crosstab(
        df["outage_status"],
        df["crew_present_flag"]
    ).to_string()
)

# ==================================================
# STEP 15: REMAINING ETR BY OUTAGE STATUS
# ==================================================

status_summary = df.groupby(
    "outage_status"
).agg(
    incidents=("incident_id", "size"),
    mean_elapsed_hours=("duration_hours", "mean"),
    mean_remaining_hours=("remaining_time_hours", "mean"),
    median_remaining_hours=("remaining_time_hours", "median"),
    reported_crews=("crew_present_flag", "sum")
)

print("\n--- Estimated Remaining Time by Outage Status ---")
print(status_summary.round(2).to_string())

# ==================================================
# STEP 16: REMAINING ETR BY DEVICE TYPE
# ==================================================

device_summary = df.groupby("device").agg(
    incidents=("incident_id", "size"),
    mean_elapsed_hours=("duration_hours", "mean"),
    mean_remaining_hours=("remaining_time_hours", "mean"),
    median_remaining_hours=("remaining_time_hours", "median")
)

print("\n--- Estimated Remaining Time by Device ---")
print(device_summary.round(2).to_string())

# ==================================================
# FINAL VALIDATION
# ==================================================

numeric_columns = [
    "original_customers",
    "current_customers",
    "calls",
    "duration_hours",
    "remaining_time_hours",
    "rough_customer_hours"
]

assert df[numeric_columns].notna().all().all()
assert (df[numeric_columns] >= 0).all().all()

assert df["crew_present_flag"].sum() == 18
assert df["unassigned_status_flag"].sum() == 26

assert len(df) == 45
assert len(df.columns) == 63

print("\n--- Operational Indicator Validation ---")
print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 17: ASSIGN SNAPSHOT METADATA
# ==================================================

df["snapshot_id"] = "INFOVIEW_2020-09-22_EXPORT_01"

df["source_workbook_date"] = pd.Timestamp(
    "2026-01-19"
)

df["inferred_snapshot_datetime"] = (
    df["inferred_reporting_from_duration"]
    .dt.round("min")
)

df["workbook_date_mismatch_flag"] = (
    df["source_workbook_date"].dt.normalize()
    != df["inferred_snapshot_datetime"].dt.normalize()
)

# ==================================================
# STEP 18: GENERATE PRIMARY KEYS
# ==================================================

df["infoview_record_id"] = (
    "INF-"
    + df["snapshot_id"].astype("string")
    + "-"
    + df["source_row"].astype("string").str.zfill(5)
)

primary_key = df.pop("infoview_record_id")

df.insert(0, "infoview_record_id", primary_key)

df = df.reset_index(drop=True)

# ==================================================
# STEP 19: FINAL VALIDATION
# ==================================================

assert len(df) == 45
assert len(df.columns) == 68

assert df["infoview_record_id"].is_unique
assert df["infoview_record_id"].notna().all()

assert df["inferred_snapshot_datetime"].nunique() == 1

assert df["workbook_date_mismatch_flag"].sum() == 45

assert not df.duplicated([
    "snapshot_id",
    "incident_id"
]).any()

assert not df.duplicated([
    "source_file",
    "source_sheet",
    "source_row"
]).any()

print("\n--- Final Infoview Validation ---")

print(f"Total records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")

print(
    f"Unique primary keys: "
    f"{df['infoview_record_id'].nunique():,}"
)

print(f"Distinct incidents: {df['incident_id'].nunique()}")
print(f"Total snapshots: {df['snapshot_id'].nunique()}")

print("\n--- Snapshot Metadata ---")

print(
    df[[
        "snapshot_id",
        "source_workbook_date",
        "inferred_snapshot_datetime",
        "reporting_time_verification_status"
    ]].drop_duplicates().to_string(index=False)
)

print(
    f"\nWorkbook date mismatches: "
    f"{df['workbook_date_mismatch_flag'].sum()}"
)

print("\n--- Final Schema ---")
print(df.dtypes.to_string())

# ==================================================
# STEP 20: SAVE CLEANED_DIR TABLE
# ==================================================

output_path = CLEANED_DIR / "infoview_export.parquet"

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

print("\n--- Cleaned Infoview Export Summary ---")

print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
