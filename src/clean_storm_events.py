
from pathlib import Path
import pandas as pd
from _read_inputs import read_input, prepare_directories

prepare_directories()

ROOT_DIR = Path(__file__).resolve().parents[1]
CLEANED_DIR = ROOT_DIR / "data" / "cleaned"

df = read_input("storm_events")

original_count = len(df)

# ==================================================
# STEP 1: STANDARDIZE COLUMN NAMES
# ==================================================

column_mapping = {
    "Storm ID": "storm_id",
    "Storm ID Validation": "storm_id_validation",
    "Storm Name": "storm_name",
    "Weather Type 1": "weather_type_1",
    "Weather Type 2": "weather_type_2",
    "Weather Type 3": "weather_type_3",
    "Storm Start Time": "storm_start_datetime",
    "Storm End Time": "storm_end_datetime",
    "Final Restoration Time": "final_restoration_datetime",
    "ESRP Level": "esrp_level",
    "Event Day": "event_day",
    "Event Status": "event_status",
    "Month Year": "month_year",
    "Year": "year"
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

print("\n--- Missing Value Validation ---")
print(df.isna().sum())

# ==================================================
# STEP 3: STANDARDIZE TIMESTAMPS
# ==================================================

datetime_columns = [
    "storm_start_datetime",
    "storm_end_datetime",
    "final_restoration_datetime"
]

print("\n--- Timestamp Validation ---")

for column in datetime_columns:

    parsed = pd.to_datetime(
        df[column],
        format="ISO8601",
        errors="coerce"
    )

    df[f"{column}_invalid"] = (
        parsed.isna() & df[column].notna()
    )

    df[column] = parsed

    print(
        f"{column}: "
        f"{df[f'{column}_invalid'].sum()} invalid"
    )

# ==================================================
# VALIDATION
# ==================================================

assert len(df) == original_count
assert df.columns.is_unique

print("\n--- Transformation Summary ---")
print(f"Original records: {original_count:,}")
print(f"Current records: {len(df):,}")
print(f"Records removed: {original_count - len(df):,}")
print(f"Total columns: {len(df.columns)}")

print("\nValidation: PASSED")


# ==================================================
# STEP 4: DATE FORMAT INVESTIGATION
# ==================================================

month_year_parsed = pd.to_datetime(
    df["month_year"],
    format="ISO8601",
    errors="coerce"
)

# Generate possible day/month reversal
def swap_day_month(timestamp):

    if pd.isna(timestamp):
        return pd.NaT

    if timestamp.day > 12:
        return pd.NaT

    if timestamp.day == timestamp.month:
        return pd.NaT

    return timestamp.replace(
        month=timestamp.day,
        day=timestamp.month
    )

# Create a temporary investigation dataframe
review = df[[
    "source_row",
    "storm_id",
    "storm_name",
    "month_year",
    "storm_start_datetime",
    "storm_end_datetime",
    "final_restoration_datetime"
]].copy()

# Generate alternative date candidates
for column in datetime_columns:

    review[f"{column}_swapped"] = (
        df[column].apply(swap_day_month)
    )

# Compare storm start against reported month/year
start_month = df["storm_start_datetime"].dt.to_period("M")
reference_month = month_year_parsed.dt.to_period("M")

swapped_month = (
    review["storm_start_datetime_swapped"]
    .dt.to_period("M")
)

comparable = (
    start_month.notna()
    & reference_month.notna()
)

month_mismatch = (
    comparable
    & (start_month != reference_month)
)

swap_matches_reference = (
    month_mismatch
    & (swapped_month == reference_month)
)

print("\n--- Date Format Investigation ---")

print(f"Parseable Month Year values: {month_year_parsed.notna().sum()}")
print(f"Comparable storm start dates: {comparable.sum()}")
print(f"Month/year mismatches: {month_mismatch.sum()}")
print(f"Swapped dates matching reference: {swap_matches_reference.sum()}")

print("\n--- Possible Storm Start Date Reversals ---")

print(
    review.loc[
        swap_matches_reference,
        [
            "storm_id",
            "month_year",
            "storm_start_datetime",
            "storm_start_datetime_swapped"
        ]
    ].to_string(index=False)
)

# Investigate unusually long storm durations
storm_duration = (
    df["storm_end_datetime"]
    - df["storm_start_datetime"]
).dt.total_seconds() / 3600

print("\n--- Storm Duration Investigation ---")
print(f"Negative durations: {(storm_duration < 0).sum()}")
print(f"Durations exceeding 7 days: {(storm_duration > 168).sum()}")
print(f"Durations exceeding 30 days: {(storm_duration > 720).sum()}")

assert len(df) == original_count

print("\nValidation: PASSED")


# ==================================================
# STEP 5: PROPOSE STORM START DATE CORRECTIONS
# ==================================================

review["proposed_start_datetime"] = pd.NaT

review["start_date_review_status"] = "unresolved"

# Original date matches reference month
original_matches = comparable & ~month_mismatch

review.loc[
    original_matches,
    "proposed_start_datetime"
] = df["storm_start_datetime"]

review.loc[
    original_matches,
    "start_date_review_status"
] = "original_matches_reference"

# Swapped date matches reference month
review.loc[
    swap_matches_reference,
    "proposed_start_datetime"
] = review["storm_start_datetime_swapped"]

review.loc[
    swap_matches_reference,
    "start_date_review_status"
] = "swap_matches_reference"

# Records without a reference month
no_reference = (
    df["storm_start_datetime"].notna()
    & reference_month.isna()
)

unambiguous = (
    no_reference
    & review["storm_start_datetime_swapped"].isna()
)

review.loc[
    unambiguous,
    "proposed_start_datetime"
] = df["storm_start_datetime"]

review.loc[
    unambiguous,
    "start_date_review_status"
] = "no_reference_unambiguous"

ambiguous = (
    no_reference
    & review["storm_start_datetime_swapped"].notna()
)

review.loc[
    ambiguous,
    "start_date_review_status"
] = "no_reference_ambiguous"

# Missing storm start dates
review.loc[
    df["storm_start_datetime"].isna(),
    "start_date_review_status"
] = "missing_start"

# Reference conflicts
review.loc[
    month_mismatch & ~swap_matches_reference,
    "start_date_review_status"
] = "reference_conflict"

# ==================================================
# VALIDATION
# ==================================================

print("\n--- Storm Start Date Review ---")

print(
    review["start_date_review_status"]
    .value_counts()
    .to_string()
)

print(
    f"\nProposed start dates: "
    f"{review['proposed_start_datetime'].notna().sum()}"
)

print(
    f"Unresolved or missing start dates: "
    f"{review['proposed_start_datetime'].isna().sum()}"
)

# Export review results
output_path = (
    ROOT_DIR / "docs" / "storm_start_date_review.csv"
)

review.to_csv(output_path, index=False)

assert len(review) == original_count
assert len(df) == original_count

print(f"Review saved to: {output_path}")
print("Validation: PASSED")


# ==================================================
# STEP 6: PROPOSE END AND RESTORATION DATES
# ==================================================

def propose_date(start, original, swapped, max_days):

    if pd.isna(original):
        return pd.NaT, "missing_timestamp"

    if pd.isna(start):
        return pd.NaT, "unresolved_start"

    upper_limit = start + pd.Timedelta(days=max_days)

    original_valid = (
        start <= original <= upper_limit
    )

    swapped_valid = (
        pd.notna(swapped)
        and start <= swapped <= upper_limit
    )

    if original_valid and swapped_valid:
        return pd.NaT, "multiple_plausible_dates"

    if original_valid:
        return original, "original_within_window"

    if swapped_valid:
        return swapped, "swap_within_window"

    return pd.NaT, "outside_review_window"


# Configure exploratory review windows
date_configs = [
    ("storm_end_datetime", "end", 7),
    ("final_restoration_datetime", "restoration", 30)
]

for column, label, max_days in date_configs:

    results = [
        propose_date(start, original, swapped, max_days)
        for start, original, swapped in zip(
            review["proposed_start_datetime"],
            review[column],
            review[f"{column}_swapped"]
        )
    ]

    review[f"proposed_{label}_datetime"] = pd.to_datetime(
        [result[0] for result in results]
    )

    review[f"{label}_date_review_status"] = [
        result[1] for result in results
    ]

    print(f"\n--- {label.title()} Date Review ---")

    print(
        review[f"{label}_date_review_status"]
        .value_counts()
        .to_string()
    )

    print(
        f"Proposed dates: "
        f"{review[f'proposed_{label}_datetime'].notna().sum()}"
    )

# ==================================================
# CROSS-CHECK PROPOSED DATES
# ==================================================

complete = review[[
    "proposed_start_datetime",
    "proposed_end_datetime",
    "proposed_restoration_datetime"
]].notna().all(axis=1)

restoration_before_end = (
    complete
    & (
        review["proposed_restoration_datetime"]
        < review["proposed_end_datetime"]
    )
)

print("\n--- Proposed Date Summary ---")
print(f"Total storm records: {len(review)}")
print(f"Complete proposed timelines: {complete.sum()}")
print(f"Incomplete timelines: {(~complete).sum()}")
print(f"Restoration before storm end: {restoration_before_end.sum()}")

# Export review results
output_path = (
    ROOT_DIR / "docs" / "storm_datetime_review.csv"
)

review.to_csv(output_path, index=False)

assert len(review) == original_count
assert len(df) == original_count

print(f"\nReview saved to: {output_path}")
print("Validation: PASSED")


# ==================================================
# STEP 7: STORM DATA QUALITY FLAGS
# ==================================================

# Transfer proposed dates and review classifications
review_columns = [
    "proposed_start_datetime",
    "proposed_end_datetime",
    "proposed_restoration_datetime",
    "start_date_review_status",
    "end_date_review_status",
    "restoration_date_review_status"
]

for column in review_columns:
    df[column] = review[column]

# Flag incomplete proposed timelines
df["timeline_incomplete_flag"] = ~complete

# Flag records requiring day/month corrections
df["date_swap_proposed_flag"] = (
    df["start_date_review_status"].eq("swap_matches_reference")
    | df["end_date_review_status"].eq("swap_within_window")
    | df["restoration_date_review_status"].eq("swap_within_window")
)

# Flag nonstandard or source-invalid storm IDs
df["storm_id_quality_flag"] = (
    ~df["storm_id"].str.fullmatch(
        r"\d{4}-\d{3}", na=False
    )
    | df["storm_id_validation"].eq("Invalid").fillna(False)
)

# Flag unexpected Event Day classifications
expected_event_days = [
    "Major",
    "Extreme",
    "Significant"
]

df["event_day_unexpected_flag"] = (
    df["event_day"].notna()
    & ~df["event_day"].isin(expected_event_days)
)

# Flag proposed restoration before storm end
df["proposed_restoration_before_end_flag"] = (
    restoration_before_end.astype("boolean")
)

df.loc[
    ~complete,
    "proposed_restoration_before_end_flag"
] = pd.NA

# ==================================================
# VALIDATION
# ==================================================

quality_flags = [
    "timeline_incomplete_flag",
    "date_swap_proposed_flag",
    "storm_id_quality_flag",
    "event_day_unexpected_flag",
    "proposed_restoration_before_end_flag"
]

print("\n--- Storm Data Quality Flags ---")

for column in quality_flags:
    print(f"{column}: {df[column].sum():,}")

print("\n--- Incomplete Storm Timelines ---")

print(
    df.loc[
        df["timeline_incomplete_flag"],
        [
            "storm_id",
            "storm_name",
            "start_date_review_status",
            "end_date_review_status",
            "restoration_date_review_status"
        ]
    ].to_string(index=False)
)

assert len(df) == original_count
assert df.columns.is_unique
assert len(df.columns) == 31

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 8: STANDARDIZE REMAINING DATA TYPES
# ==================================================

integer_columns = [
    "year",
    "esrp_level",
    "source_row"
]

for column in integer_columns:

    df[column] = pd.to_numeric(
        df[column],
        errors="raise"
    ).astype("Int64")

# Standardize reference month
df["month_year"] = month_year_parsed

# ==================================================
# STEP 9: CALCULATE PROPOSED DURATIONS
# ==================================================

df["proposed_storm_duration_hours"] = (
    df["proposed_end_datetime"]
    - df["proposed_start_datetime"]
).dt.total_seconds().div(3600).astype("Float64")

df["proposed_event_duration_hours"] = (
    df["proposed_restoration_datetime"]
    - df["proposed_start_datetime"]
).dt.total_seconds().div(3600).astype("Float64")

df["proposed_post_storm_restoration_hours"] = (
    df["proposed_restoration_datetime"]
    - df["proposed_end_datetime"]
).dt.total_seconds().div(3600).astype("Float64")

# ==================================================
# VALIDATION
# ==================================================

duration_columns = [
    "proposed_storm_duration_hours",
    "proposed_event_duration_hours",
    "proposed_post_storm_restoration_hours"
]

print("\n--- Proposed Duration Statistics ---")

print(
    df[duration_columns]
    .describe()
    .round(2)
    .to_string()
)

print("\n--- Duration Quality Validation ---")

for column in duration_columns:

    print(f"\n{column}")
    print(f"Available: {df[column].notna().sum()}")
    print(f"Missing: {df[column].isna().sum()}")
    print(f"Negative: {(df[column] < 0).sum()}")

assert len(df) == original_count
assert len(df.columns) == 34

assert (df["proposed_storm_duration_hours"] < 0).sum() == 0
assert (df["proposed_event_duration_hours"] < 0).sum() == 0

print(f"\nTotal records: {len(df):,}")
print(f"Total columns: {len(df.columns)}")
print("Validation: PASSED")


# ==================================================
# STEP 10: GENERATE PRIMARY KEY
# ==================================================

df["storm_record_id"] = (
    "STM-HIST-"
    + df["source_row"].astype("string").str.zfill(6)
)

# All proposed timelines require verification
df["timeline_verification_status"] = "unverified"

# Move primary key to first column
columns = ["storm_record_id"] + [
    column for column in df.columns
    if column != "storm_record_id"
]

df = df[columns].reset_index(drop=True)

assert df["storm_record_id"].is_unique
assert df["storm_record_id"].notna().all()

# ==================================================
# STEP 11: SAVE CLEANED_DIR TABLE
# ==================================================

CLEANED_DIR.mkdir(parents=True, exist_ok=True)

output_path = CLEANED_DIR / "storm_events.parquet"

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

assert len(saved_df) == original_count
assert len(saved_df.columns) == 36

print("\n--- Cleaned Storm Table Validation ---")
print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"Unique primary keys: {saved_df['storm_record_id'].nunique()}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")
print(f"Saved to: {output_path}")
print("Validation: PASSED")

# ==================================================
# STEP 12: DATE VERIFICATION REGISTER
# ==================================================

verification = df[[
    "storm_record_id",
    "storm_id",
    "storm_name",
    "year",
    "storm_start_datetime",
    "storm_end_datetime",
    "final_restoration_datetime",
    "proposed_start_datetime",
    "proposed_end_datetime",
    "proposed_restoration_datetime",
    "timeline_incomplete_flag",
    "date_swap_proposed_flag",
    "timeline_verification_status",
    "source_row"
]].copy()

verification["review_priority"] = "normal"

historical_period = (
    verification["year"].between(2016, 2025)
    .fillna(False)
)

verification.loc[
    historical_period
    & (
        verification["timeline_incomplete_flag"]
        | verification["date_swap_proposed_flag"]
    ),
    "review_priority"
] = "high"

# Prioritize Dorian and Fiona
verification.loc[
    verification["storm_id"].isin([
        "2019-004",
        "2022-010"
    ]),
    "review_priority"
] = "critical"

register_path = (
    ROOT_DIR / "docs" / "storm_verification_register.csv"
)

verification.to_csv(register_path, index=False)

print("\n--- Storm Verification Register ---")
print(f"Records requiring verification: {len(verification)}")
print(verification["review_priority"].value_counts())
print(f"Saved to: {register_path}")
print("Validation: PASSED")
