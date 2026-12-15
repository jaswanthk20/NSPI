
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file = RAW_DIR / (
    "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
)

# ==================================================
# STEP 1: LOAD ETR SUMMARY
# ==================================================

raw = pd.read_excel(
    file,
    sheet_name="ETR Summary",
    header=None,
    dtype="string"
)

summary = raw.iloc[2:79, [0, 1, 10, 11, 12, 13, 14]].copy()

summary.columns = [
    "etr_profile",
    "customer_band",
    "rev_1",
    "rev_2",
    "rev_3",
    "rev_4",
    "rev_5"
]

summary["etr_profile"] = (
    summary["etr_profile"]
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
    .ffill()
)

summary["customer_band"] = summary["customer_band"].str.strip()

revision_columns = [
    "rev_1", "rev_2", "rev_3", "rev_4", "rev_5"
]

assert len(summary) == 77
assert summary["etr_profile"].nunique() == 11
assert not summary.duplicated(
    ["etr_profile", "customer_band"]
).any()

# ==================================================
# STEP 2: CLASSIFY ETR VALUES
# ==================================================

def classify_etr(value):

    if pd.isna(value):
        return "missing"

    text = str(value).strip()

    if text.upper() == "DEFAULT":
        return "default_instruction"

    if "elapsed" in text.lower():
        return "elapsed_hours"

    parsed = pd.to_datetime(text, errors="coerce")

    if pd.notna(parsed):
        return "fixed_datetime"

    return "unclassified"

# ==================================================
# STEP 3: ANALYZE CONSECUTIVE REVISIONS
# ==================================================

transition_records = []

for previous, current in zip(
    revision_columns[:-1],
    revision_columns[1:]
):

    comparison = summary[[
        "etr_profile",
        "customer_band",
        previous,
        current
    ]].copy()

    comparison = comparison.rename(columns={
        previous: "previous_etr",
        current: "current_etr"
    })

    comparison["transition"] = previous + " -> " + current

    comparison["previous_type"] = (
        comparison["previous_etr"].map(classify_etr)
    )

    comparison["current_type"] = (
        comparison["current_etr"].map(classify_etr)
    )

    comparison["type_changed"] = (
        comparison["previous_type"]
        != comparison["current_type"]
    )

    comparison["value_changed"] = (
        comparison["previous_etr"]
        != comparison["current_etr"]
    )

    fixed = (
        comparison["previous_type"].eq("fixed_datetime")
        & comparison["current_type"].eq("fixed_datetime")
    )

    comparison["deadline_shift_hours"] = float("nan")

    comparison.loc[fixed, "deadline_shift_hours"] = (
        pd.to_datetime(comparison.loc[fixed, "current_etr"])
        - pd.to_datetime(comparison.loc[fixed, "previous_etr"])
    ).dt.total_seconds() / 3600

    transition_records.append(comparison)

transitions = pd.concat(
    transition_records,
    ignore_index=True
)

print("\n--- ETR Revision Transition Summary ---")

for transition, group in transitions.groupby(
    "transition",
    sort=False
):

    shift = group["deadline_shift_hours"]

    print(f"\n{transition}")
    print(f"Profile-band combinations: {len(group)}")
    print(f"Assignment type changes: {group['type_changed'].sum()}")
    print(f"ETR value changes: {group['value_changed'].sum()}")
    print(f"Comparable fixed deadlines: {shift.notna().sum()}")
    print(f"Deadlines extended: {(shift > 0).sum()}")
    print(f"Deadlines shortened: {(shift < 0).sum()}")
    print(f"Deadlines unchanged: {(shift == 0).sum()}")

    if shift.notna().any():
        print(shift.describe().round(2).to_string())

# ==================================================
# STEP 4: IDENTIFY DEFAULT PROFILES
# ==================================================

defaults = summary.loc[
    summary["rev_5"].str.strip().str.upper().eq("DEFAULT")
]

print("\n--- REV 5 Default Profiles ---")
print(defaults["etr_profile"].value_counts())

# ==================================================
# STEP 5: RECONCILE SUMMARY AND MATRIX PROFILES
# ==================================================

matrix = pd.read_excel(
    file,
    sheet_name="ETR Matrix",
    header=None,
    skiprows=1,
    nrows=54,
    usecols="B:C",
    dtype="string"
)

matrix.columns = ["matrix_profile", "priority"]

profile_mapping = {
    "CAPE BRETON RURAL": "Cape BretonRural",
    "CAPE BRETON URBAN": "Cape BretonUrban",
    "METRO CITY CENTER": "MetroCity Center",
    "METRO RURAL": "MetroRural",
    "METRO URBAN": "MetroUrban",
    "NORTHEAST RURAL": "NortheastRural",
    "NORTHEAST URBAN": "NortheastUrban",
    "WESTERN RURAL": "WestRural",
    "WESTERN URBAN": "WestUrban"
}

profiles = summary[["etr_profile"]].drop_duplicates().copy()

profiles["candidate_matrix_profile"] = (
    profiles["etr_profile"].map(profile_mapping)
)

profiles["matrix_match_flag"] = (
    profiles["candidate_matrix_profile"]
    .isin(matrix["matrix_profile"])
)

print("\n--- Summary-Matrix Profile Reconciliation ---")
print(profiles.to_string(index=False))

print("\n--- Matrix Priority Distribution ---")

print(
    pd.crosstab(
        matrix["matrix_profile"],
        matrix["priority"]
    ).to_string()
)

# ==================================================
# FINAL VALIDATION
# ==================================================

assert len(transitions) == 308
assert len(defaults) == 21
assert len(matrix) == 54
assert profiles["matrix_match_flag"].sum() == 9

assert not matrix.duplicated(
    ["matrix_profile", "priority"]
).any()

print("\n--- Revision Transition Validation ---")

print(f"Revision transitions: {len(transitions)}")
print(f"Summary profiles: {len(profiles)}")
print(f"Candidate matched profiles: {profiles['matrix_match_flag'].sum()}")
print(f"Unmatched profiles: {(~profiles['matrix_match_flag']).sum()}")

print("Validation: PASSED")
