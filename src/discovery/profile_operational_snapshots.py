
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

snapshots = {}

# ==================================================
# STEP 1: IDENTIFY INCIDENT RECORDS
# ==================================================

for file in sorted(RAW_DIR.glob("*.xlsx")):

    if file.name.startswith("~$"):
        continue

    with pd.ExcelFile(file) as workbook:

        for sheet in workbook.sheet_names:

            if sheet not in [
                "Active Event Data",
                "Infoview Export"
            ]:
                continue

            df = pd.read_excel(
                workbook,
                sheet_name=sheet,
                dtype="string",
                keep_default_na=False
            )

            df.columns = df.columns.str.strip()

            for column in df.columns:

                values = df[column].astype("string").str.strip()

                df[column] = values.mask(
                    values.str.lower().isin([
                        "", "null", "<na>"
                    ]),
                    pd.NA
                )

            id_column = (
                "UID"
                if sheet == "Active Event Data"
                else "Incident #"
            )

            incident_present = df[id_column].notna()

            valid_id = df[id_column].str.fullmatch(
                r"INC\s+\d+(?:-\d+)?",
                na=False
            )

            incidents = df.loc[incident_present].copy()

            # Check whether rows without IDs contain
            # substantive incident information
            core_columns = (
                ["No", "Feeder", "Create Time", "Begin time"]
                if sheet == "Active Event Data"
                else ["Feeder", "Begin Time", "First Call"]
            )

            missing_id_with_data = (
                ~incident_present
                & df[core_columns].notna().any(axis=1)
            )

            snapshots[file.name] = incidents

            print("\n" + "=" * 70)
            print(f"Workbook: {file.name}")
            print(f"Sheet: {sheet}")

            print("\n--- Incident Record Assessment ---")

            print(f"Total data rows: {len(df):,}")
            print(f"Rows with incident IDs: {incident_present.sum():,}")
            print(f"Rows without incident IDs: {(~incident_present).sum():,}")
            print(f"Missing IDs with core data: {missing_id_with_data.sum():,}")
            print(f"Standard incident IDs: {valid_id.sum():,}")

            print(
                f"Nonstandard incident IDs: "
                f"{(incident_present & ~valid_id).sum():,}"
            )

            print(
                f"Unique incident IDs: "
                f"{incidents[id_column].nunique():,}"
            )

            print(
                f"Repeated incident ID records: "
                f"{incidents[id_column].duplicated(keep=False).sum():,}"
            )

            print(
                f"Exact duplicate records: "
                f"{incidents.duplicated().sum():,}"
            )

            print("\n--- Missing Values in Incident Records ---")

            print(incidents.isna().sum().to_string())

            print("\n--- Repeated Incident IDs ---")

            repeated = incidents.loc[
                incidents[id_column].duplicated(keep=False)
            ]

            print(
                repeated[id_column]
                .value_counts()
                .head(10)
                .to_string()
            )

# ==================================================
# STEP 2: COMPARE DECEMBER INCIDENT COVERAGE
# ==================================================

dec_1600 = snapshots[
    "Events by ETR 2025.12.04 1600 All Events.xlsx"
]

dec_1700 = snapshots[
    "Events by ETR 2025.12.04 1700 All Events.xlsx"
]

ids_1600 = set(dec_1600["UID"])
ids_1700 = set(dec_1700["UID"])

common_ids = ids_1600 & ids_1700
disappeared_ids = ids_1600 - ids_1700
newly_observed_ids = ids_1700 - ids_1600

print("\n--- December Snapshot Incident Comparison ---")

print(f"16:00 unique incidents: {len(ids_1600)}")
print(f"17:00 unique incidents: {len(ids_1700)}")
print(f"Common incidents: {len(common_ids)}")
print(f"No longer observed at 17:00: {len(disappeared_ids)}")
print(f"Newly observed at 17:00: {len(newly_observed_ids)}")

assert len(common_ids) + len(disappeared_ids) == len(ids_1600)
assert len(common_ids) + len(newly_observed_ids) == len(ids_1700)

print("\nValidation: PASSED")


# ==================================================
# STEP 3: OPERATIONAL TIMESTAMP INVESTIGATION
# ==================================================

def parse_datetime(series):

    values = (
        series.astype("string")
        .str.replace(r"(?i)a\.m\.", "AM", regex=True)
        .str.replace(r"(?i)p\.m\.", "PM", regex=True)
    )

    return pd.to_datetime(
        values,
        format="mixed",
        errors="coerce"
    )


for filename, incidents in snapshots.items():

    if "UID" not in incidents.columns:
        continue

    print("\n" + "=" * 70)
    print(f"Workbook: {filename}")

    created = parse_datetime(incidents["Create Time"])
    begin = parse_datetime(incidents["Begin time"])
    restore = parse_datetime(incidents["Restore Time"])

    duration = pd.to_numeric(
        incidents["Dur-Hr"],
        errors="coerce"
    ).astype("float64")

    print("\n--- Timestamp Parsing ---")

    for name, values in [
        ("Create Time", created),
        ("Begin Time", begin),
        ("Restore Time", restore)
    ]:

        print(f"\n{name}")
        print(f"Unparseable or missing: {values.isna().sum()}")
        print(f"Earliest: {values.min()}")
        print(f"Latest: {values.max()}")

    print("\n--- Most Frequent Restore Timestamps ---")
    print(restore.value_counts().head(10).to_string())

    # Calculate elapsed duration using recorded timestamps
    calculated_duration = (
        restore - begin
    ).dt.total_seconds() / 3600

    difference = calculated_duration - duration

    print("\n--- Duration Reconciliation ---")

    print(f"Invalid or missing duration: {duration.isna().sum()}")
    print(f"Negative recorded durations: {(duration < 0).sum()}")
    print(f"Begin after create: {(begin > created).sum()}")
    print(f"Restore before begin: {(restore < begin).sum()}")

    print(
        f"Duration mismatch exceeding 1 minute: "
        f"{(difference.abs() > 1 / 60).sum()}"
    )

    print("\nDuration difference in hours:")
    print(difference.describe().round(3).to_string())

    # Reconstruct possible duration reference timestamp
    inferred_reference = begin + pd.to_timedelta(
        duration,
        unit="h"
    )

    print("\n--- Inferred Duration Reference Times ---")

    print(
        inferred_reference.dt.round("min")
        .value_counts()
        .head(10)
        .to_string()
    )

    print(f"Earliest inferred reference: {inferred_reference.min()}")
    print(f"Latest inferred reference: {inferred_reference.max()}")

print("\nActive Event timestamp investigation completed.")

# ==================================================
# STEP 4: INFOVIEW TIMESTAMP INVESTIGATION
# ==================================================

infoview = snapshots[
    "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
]

begin = parse_datetime(infoview["Begin Time"])
first_call = parse_datetime(infoview["First Call"])
etr = parse_datetime(infoview["ETR"])

elapsed = pd.to_numeric(
    infoview["Dur-Hrs"],
    errors="coerce"
).astype("float64")

remaining = pd.to_numeric(
    infoview["Rest tm"],
    errors="coerce"
).astype("float64")

reference_from_elapsed = (
    begin + pd.to_timedelta(elapsed, unit="h")
)

reference_from_remaining = (
    etr - pd.to_timedelta(remaining, unit="h")
)

print("\n--- Infoview Timestamp Assessment ---")

print(f"Earliest begin: {begin.min()}")
print(f"Latest begin: {begin.max()}")
print(f"Earliest first call: {first_call.min()}")
print(f"Latest first call: {first_call.max()}")
print(f"Earliest ETR: {etr.min()}")
print(f"Latest ETR: {etr.max()}")

print("\n--- Inferred Reference from Elapsed Duration ---")

print(
    reference_from_elapsed.dt.round("min")
    .value_counts()
    .head(10)
    .to_string()
)

print("\n--- Inferred Reference from Remaining Duration ---")

print(
    reference_from_remaining.dt.round("min")
    .value_counts()
    .head(10)
    .to_string()
)

reference_difference = (
    reference_from_elapsed - reference_from_remaining
).dt.total_seconds() / 3600

print("\n--- Reference Time Difference (Hours) ---")
print(reference_difference.describe().round(3).to_string())

print("\nTimestamp investigation completed.")


# ==================================================
# STEP 5: DECEMBER INCIDENT-LEVEL CHANGES
# ==================================================

earlier = dec_1600.set_index("UID").loc[
    sorted(common_ids)
].copy()

later = dec_1700.set_index("UID").loc[
    sorted(common_ids)
].copy()

changes = pd.DataFrame(index=earlier.index)

# Compare categorical attributes
categorical_columns = [
    "Feeder",
    "Territory",
    "Depot",
    "Region",
    "Type",
    "Size"
]

print("\n--- Categorical Attribute Changes ---")

for column in categorical_columns:

    changed = ~(
        earlier[column].eq(later[column]).fillna(False)
        | (
            earlier[column].isna()
            & later[column].isna()
        )
    )

    print(f"{column}: {changed.sum()}")

# ==================================================
# STEP 6: TIMESTAMP CHANGES
# ==================================================

for column in ["Create Time", "Begin time", "Restore Time"]:

    old = parse_datetime(earlier[column])
    new = parse_datetime(later[column])

    changes[f"{column}_change_hours"] = (
        new - old
    ).dt.total_seconds() / 3600

print("\n--- Timestamp Changes (Hours) ---")

print(
    changes.describe()
    .round(3)
    .to_string()
)

# ==================================================
# STEP 7: NUMERICAL ATTRIBUTE CHANGES
# ==================================================

numeric_columns = {
    "Dur-Hr": "duration",
    "Calls": "calls",
    "Unrestored Cust": "unrestored_customers",
    "CH": "customer_hours",
    "Rough CH": "rough_customer_hours"
}

print("\n--- Numerical Attribute Changes ---")

for original, standardized in numeric_columns.items():

    old = pd.to_numeric(
        earlier[original],
        errors="coerce"
    )

    new = pd.to_numeric(
        later[original],
        errors="coerce"
    )

    difference = new - old

    changes[f"{standardized}_change"] = difference

    print(f"\n{standardized}")
    print(f"Increased: {(difference > 0).sum()}")
    print(f"Decreased: {(difference < 0).sum()}")
    print(f"Unchanged: {(difference == 0).sum()}")
    print(f"Unavailable: {difference.isna().sum()}")
    print(f"Mean change: {difference.mean():.3f}")

# ==================================================
# STEP 8: REPORTING TIME CHANGES
# ==================================================

old_reference = (
    parse_datetime(earlier["Begin time"])
    + pd.to_timedelta(
        pd.to_numeric(
            earlier["Dur-Hr"]
        ).astype("float64"),
        unit="h"
    )
)

new_reference = (
    parse_datetime(later["Begin time"])
    + pd.to_timedelta(
        pd.to_numeric(
            later["Dur-Hr"]
        ).astype("float64"),
        unit="h"
    )
)

changes["inferred_reporting_gap_hours"] = (
    new_reference - old_reference
).dt.total_seconds() / 3600

print("\n--- Inferred Reporting Interval ---")

print(
    changes["inferred_reporting_gap_hours"]
    .describe()
    .round(3)
    .to_string()
)

# ==================================================
# STEP 9: INVESTIGATE BEGIN TIME CHANGES
# ==================================================

begin_changed = changes.loc[
    changes["Begin time_change_hours"].abs() > 0
]

print("\n--- Incidents with Changed Begin Times ---")

print(begin_changed.to_string())

# ==================================================
# VALIDATION
# ==================================================

assert len(changes) == 30
assert changes.index.is_unique

print("\n--- Incident Change Analysis Validation ---")
print(f"Common incidents analyzed: {len(changes)}")
print("Validation: PASSED")


# ==================================================
# STEP 10: CUSTOMER IMPACT METRICS
# ==================================================

import numpy as np

for filename, incidents in snapshots.items():

    if "UID" not in incidents.columns:
        continue

    print("\n" + "=" * 70)
    print(f"Workbook: {filename}")

    customer_column = (
        "Unrestored Cust"
        if "Unrestored Cust" in incidents.columns
        else "Customer"
    )

    numeric_columns = {
        customer_column: "customers",
        "Dur-Hr": "duration",
        "Calls": "calls",
        "CH": "customer_hours",
        "Rough CH": "rough_customer_hours"
    }

    metrics = pd.DataFrame(index=incidents.index)

    # ==================================================
    # NUMERIC VALUE VALIDATION
    # ==================================================

    print("\n--- Numeric Metric Validation ---")

    for original, standardized in numeric_columns.items():

        parsed = pd.to_numeric(
            incidents[original],
            errors="coerce"
        ).astype("float64")

        metrics[standardized] = parsed

        invalid = (
            incidents[original].notna()
            & parsed.isna()
        )

        print(f"\n{standardized}")
        print(f"Missing: {parsed.isna().sum()}")
        print(f"Invalid: {invalid.sum()}")
        print(f"Negative: {(parsed < 0).sum()}")
        print(f"Zero: {(parsed == 0).sum()}")

    # ==================================================
    # VALIDATE ROUGH CH FORMULA
    # ==================================================

    metrics["calculated_rough_ch"] = (
        metrics["customers"]
        * metrics["duration"]
    )

    metrics["rough_ch_difference"] = (
        metrics["rough_customer_hours"]
        - metrics["calculated_rough_ch"]
    )

    comparable = (
        metrics["rough_customer_hours"].notna()
        & metrics["calculated_rough_ch"].notna()
    )

    formula_match = pd.Series(
        np.isclose(
            metrics["rough_customer_hours"],
            metrics["calculated_rough_ch"],
            atol=0.01,
            rtol=0
        ),
        index=metrics.index
    )

    print("\n--- Rough CH Formula Validation ---")

    print(f"Comparable records: {comparable.sum()}")
    print(f"Formula matches: {(comparable & formula_match).sum()}")
    print(f"Formula mismatches: {(comparable & ~formula_match).sum()}")

    print(
        f"Maximum absolute difference: "
        f"{metrics['rough_ch_difference'].abs().max():.6f}"
    )

    # ==================================================
    # COMPARE REPORTED CH AND ROUGH CH
    # ==================================================

    ch = metrics["customer_hours"]
    rough_ch = metrics["rough_customer_hours"]

    comparable_ch = ch.notna() & rough_ch.notna()

    equal_ch = pd.Series(
        np.isclose(ch, rough_ch, atol=0.01, rtol=0),
        index=metrics.index
    )

    print("\n--- CH vs Rough CH ---")

    print(
        f"Zero CH with positive Rough CH: "
        f"{((ch == 0) & (rough_ch > 0)).sum()}"
    )

    print(
        f"Positive CH with zero Rough CH: "
        f"{((ch > 0) & (rough_ch == 0)).sum()}"
    )

    print(
        f"CH below Rough CH: "
        f"{(comparable_ch & ~equal_ch & (ch < rough_ch)).sum()}"
    )

    print(
        f"CH above Rough CH: "
        f"{(comparable_ch & ~equal_ch & (ch > rough_ch)).sum()}"
    )

    print(
        f"Approximately equal: "
        f"{(comparable_ch & equal_ch).sum()}"
    )

    # ==================================================
    # CUSTOMER IMPACT STATISTICS
    # ==================================================

    print("\n--- Customer Impact Statistics ---")

    print(
        metrics[[
            "customers",
            "duration",
            "calls",
            "customer_hours",
            "rough_customer_hours"
        ]].describe().round(2).to_string()
    )

    assert len(metrics) == len(incidents)

print("\nCustomer impact investigation completed.")
