
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"

outages = pd.read_parquet(
    SILVER_DIR / "silver_outages.parquet"
)

storms = pd.read_parquet(
    SILVER_DIR / "silver_storm_events.parquet"
)

# ==================================================
# STEP 1: SELECT HISTORICAL STORM WINDOWS
# ==================================================

historical_storms = storms.loc[
    storms["year"].between(2016, 2025).fillna(False)
    & ~storms["storm_id_quality_flag"]
].copy()

eligible_storms = historical_storms.dropna(
    subset=[
        "proposed_start_datetime",
        "proposed_end_datetime"
    ]
)

print("\n--- Historical Storm Eligibility ---")
print(f"Historical storms: {len(historical_storms)}")
print(f"Eligible proposed windows: {len(eligible_storms)}")
print(
    f"Unresolved windows: "
    f"{len(historical_storms) - len(eligible_storms)}"
)

# ==================================================
# STEP 2: TEMPORAL MATCHING
# ==================================================

matches = []

for storm in eligible_storms.itertuples(index=False):

    condition = (
        (outages["begin_datetime"] >= storm.proposed_start_datetime)
        & (outages["begin_datetime"] <= storm.proposed_end_datetime)
    )

    matched = outages.loc[
        condition,
        ["outage_record_id", "incident_id"]
    ].copy()

    matched["storm_record_id"] = storm.storm_record_id
    matched["storm_id"] = storm.storm_id
    matched["storm_name"] = storm.storm_name

    matches.append(matched)

associations = pd.concat(matches, ignore_index=True)

# ==================================================
# STEP 3: VALIDATE RELATIONSHIPS
# ==================================================

match_counts = associations.groupby(
    "outage_record_id"
).size()

print("\n--- Temporal Association Summary ---")

print(f"Total outage records: {len(outages):,}")
print(f"Total candidate associations: {len(associations):,}")
print(f"Unique matched outage records: {len(match_counts):,}")

print(
    f"Outages matching multiple storms: "
    f"{(match_counts > 1).sum():,}"
)

print(
    f"Candidate temporal coverage: "
    f"{len(match_counts) / len(outages):.2%}"
)

print("\n--- Top 15 Storms by Matched Outages ---")

print(
    associations.groupby(["storm_id", "storm_name"])
    .size()
    .sort_values(ascending=False)
    .head(15)
    .to_string()
)

assert not associations.duplicated(
    subset=["outage_record_id", "storm_record_id"]
).any()

print("\nValidation: PASSED")


# ==================================================
# STEP 4: COMPARE TEMPORAL MATCHING STRATEGIES
# ==================================================

def evaluate_window(storm_table, end_column, label):

    records = []

    for storm in storm_table.itertuples(index=False):

        start = storm.proposed_start_datetime
        end = getattr(storm, end_column)

        condition = (
            (outages["begin_datetime"] >= start)
            & (outages["begin_datetime"] <= end)
        )

        matched = outages.loc[
            condition,
            ["outage_record_id", "incident_id"]
        ].copy()

        matched["storm_record_id"] = storm.storm_record_id

        records.append(matched)

    result = pd.concat(records, ignore_index=True)

    counts = result.groupby("outage_record_id").size()

    print(f"\n--- {label} ---")
    print(f"Eligible storms: {len(storm_table)}")
    print(f"Candidate associations: {len(result):,}")
    print(f"Unique matched outages: {len(counts):,}")
    print(f"Multiple storm matches: {(counts > 1).sum():,}")
    print(f"Coverage: {len(counts) / len(outages):.2%}")

    assert not result.duplicated(
        ["outage_record_id", "storm_record_id"]
    ).any()

    return result


# Select storms with proposed full event windows
full_event_storms = historical_storms.dropna(
    subset=[
        "proposed_start_datetime",
        "proposed_restoration_datetime"
    ]
).copy()

# Select common storms for fair comparison
common_storms = full_event_storms.dropna(
    subset=["proposed_end_datetime"]
).copy()

common_storms = common_storms.loc[
    common_storms["proposed_restoration_datetime"]
    >= common_storms["proposed_end_datetime"]
]

# Strategy A: weather window
weather_matches = evaluate_window(
    common_storms,
    "proposed_end_datetime",
    "Strategy A - Weather Window"
)

# Strategy B: full event window, same storms
event_matches = evaluate_window(
    common_storms,
    "proposed_restoration_datetime",
    "Strategy B - Full Event Window"
)

# Extended coverage, including storms without end dates
extended_matches = evaluate_window(
    full_event_storms,
    "proposed_restoration_datetime",
    "Extended Full Event Window"
)

# Compare additional unique matched outages
additional_outages = (
    set(event_matches["outage_record_id"])
    - set(weather_matches["outage_record_id"])
)

print("\n--- Strategy Comparison ---")

print(
    f"Additional outages captured by full event window: "
    f"{len(additional_outages):,}"
)

print("Validation: PASSED")


# ==================================================
# STEP 5: OVERLAPPING STORM WINDOWS
# ==================================================

from itertools import combinations

# Group associated outage records by storm
storm_outage_sets = (
    extended_matches.groupby("storm_record_id")["outage_record_id"]
    .apply(set)
    .to_dict()
)

overlaps = []

for a, b in combinations(
    full_event_storms.itertuples(index=False), 2
):

    overlap_start = max(
        a.proposed_start_datetime,
        b.proposed_start_datetime
    )

    overlap_end = min(
        a.proposed_restoration_datetime,
        b.proposed_restoration_datetime
    )

    if overlap_start <= overlap_end:

        shared_outages = (
            storm_outage_sets.get(a.storm_record_id, set())
            & storm_outage_sets.get(b.storm_record_id, set())
        )

        overlaps.append({
            "storm_a": a.storm_id,
            "storm_a_name": a.storm_name,
            "storm_b": b.storm_id,
            "storm_b_name": b.storm_name,
            "overlap_start": overlap_start,
            "overlap_end": overlap_end,
            "overlap_hours": round(
                (overlap_end - overlap_start).total_seconds()
                / 3600, 2
            ),
            "shared_outage_records": len(shared_outages)
        })

overlap_summary = pd.DataFrame(overlaps)

print("\n--- Overlapping Storm Windows ---")
print(f"Overlapping storm pairs: {len(overlap_summary)}")

if not overlap_summary.empty:

    print(
        overlap_summary.sort_values(
            "shared_outage_records",
            ascending=False
        ).to_string(index=False)
    )

# Assess association ambiguity
extended_counts = extended_matches.groupby(
    "outage_record_id"
).size()

print("\n--- Storm Association Ambiguity ---")

print(
    extended_counts.value_counts()
    .sort_index()
    .rename_axis("number_of_storms")
    .to_string()
)

print(
    f"\nMaximum storms per outage: "
    f"{extended_counts.max()}"
)

assert extended_counts.sum() == len(extended_matches)

print("Validation: PASSED")
