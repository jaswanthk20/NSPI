
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

df = pd.read_parquet(
    BRONZE_DIR / "bronze_storm_events.parquet"
)

# ==================================================
# STEP 1: MISSING VALUE ASSESSMENT
# ==================================================

results = []

for column in df.columns:

    values = df[column].astype("string").str.strip()

    missing = (
        values.isna()
        | values.str.lower().isin(["", "null"])
    )

    results.append({
        "column": column,
        "missing": missing.sum(),
        "missing_pct": round(missing.mean() * 100, 2),
        "distinct_nonmissing": values.mask(missing).nunique()
    })

print("\n--- Missing Value Assessment ---")
print(pd.DataFrame(results).to_string(index=False))

# ==================================================
# STEP 2: STORM ID ASSESSMENT
# ==================================================

storm_ids = df["Storm ID"].str.strip()

print("\n--- Storm ID Assessment ---")
print(f"Total records: {len(df):,}")
print(f"Unique storm IDs: {storm_ids.nunique():,}")
print(f"Repeated storm ID records: {storm_ids.duplicated(keep=False).sum()}")

valid_format = storm_ids.str.fullmatch(
    r"\d{4}-\d{3}", na=False
)

print(f"Nonstandard storm IDs: {(~valid_format).sum()}")

print("\n--- Repeated Storm IDs ---")
print(
    df.loc[
        storm_ids.duplicated(keep=False),
        ["source_row", "Storm ID", "Storm Name"]
    ].to_string(index=False)
)

# ==================================================
# STEP 3: CATEGORICAL VALUE ASSESSMENT
# ==================================================

categorical_columns = [
    "Storm ID Validation",
    "Weather Type 1",
    "Weather Type 2",
    "Weather Type 3",
    "ESRP Level",
    "Event Day",
    "Event Status",
    "Year"
]

for column in categorical_columns:

    print(f"\n--- {column} Distribution ---")

    values = df[column].astype("string").str.strip()

    print(
        values.replace("", "[Blank]")
        .value_counts(dropna=False)
        .to_string()
    )


# ==================================================
# STEP 4: TIMESTAMP VALIDITY ASSESSMENT
# ==================================================

datetime_columns = [
    "Storm Start Time",
    "Storm End Time",
    "Final Restoration Time"
]

for column in datetime_columns:

    values = df[column].astype("string").str.strip()

    missing = (
        values.isna()
        | values.str.lower().isin(["", "null"])
    )

    parsed = pd.to_datetime(
        values.mask(missing),
        format="ISO8601",
        errors="coerce"
    )

    invalid = parsed.isna() & ~missing

    print(f"\n--- {column} Validation ---")
    print(f"Missing: {missing.sum()}")
    print(f"Invalid: {invalid.sum()}")
    print(f"Parseable: {parsed.notna().sum()}")
    print(f"Earliest: {parsed.min()}")
    print(f"Latest: {parsed.max()}")

    if invalid.any():
        print(
            df.loc[
                invalid,
                ["source_row", "Storm ID", column]
            ].to_string(index=False)
        )

    df[column] = parsed

# ==================================================
# STEP 5: CHRONOLOGICAL CONSISTENCY
# ==================================================

conditions = {
    "Storm end before start": (
        df["Storm End Time"] < df["Storm Start Time"]
    ),
    "Final restoration before storm start": (
        df["Final Restoration Time"] < df["Storm Start Time"]
    ),
    "Final restoration before storm end": (
        df["Final Restoration Time"] < df["Storm End Time"]
    )
}

inspection_columns = [
    "source_row",
    "Storm ID",
    "Storm Name",
    "Storm Start Time",
    "Storm End Time",
    "Final Restoration Time"
]

for name, condition in conditions.items():

    print(f"\n--- {name} ---")
    print(f"Records: {condition.sum()}")

    print(
        df.loc[condition, inspection_columns]
        .to_string(index=False)
    )

# ==================================================
# STEP 6: DURATION ASSESSMENT
# ==================================================

df["storm_duration_hours"] = (
    df["Storm End Time"] - df["Storm Start Time"]
).dt.total_seconds() / 3600

df["total_event_duration_hours"] = (
    df["Final Restoration Time"] - df["Storm Start Time"]
).dt.total_seconds() / 3600

df["post_storm_restoration_hours"] = (
    df["Final Restoration Time"] - df["Storm End Time"]
).dt.total_seconds() / 3600

print("\n--- Storm Duration Statistics ---")

print(
    df[[
        "storm_duration_hours",
        "total_event_duration_hours",
        "post_storm_restoration_hours"
    ]].describe().round(2).to_string()
)

# ==================================================
# STEP 7: OTHER DATA QUALITY ISSUES
# ==================================================

print("\n--- Nonstandard Storm ID ---")

print(
    df.loc[~valid_format]
    .to_string(index=False)
)

print("\n--- Suspicious Event Day ---")

print(
    df.loc[
        df["Event Day"].str.contains(
            r"\+", na=False
        )
    ].to_string(index=False)
)
