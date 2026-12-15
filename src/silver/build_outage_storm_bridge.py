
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
# STEP 1: SELECT HISTORICAL STORMS
# ==================================================

historical_storms = storms.loc[
    storms["year"].between(2016, 2025).fillna(False)
    & ~storms["storm_id_quality_flag"]
].copy()

# ==================================================
# STEP 2: CREATE CANDIDATE ASSOCIATIONS
# ==================================================

records = []

for storm in historical_storms.itertuples(index=False):

    start = storm.proposed_start_datetime
    end = storm.proposed_end_datetime
    restoration = storm.proposed_restoration_datetime

    if pd.isna(start):
        continue

    # Select the available matching window
    if pd.notna(restoration):

        window_end = restoration
        window_type = "full_event"

    elif pd.notna(end):

        window_end = end
        window_type = "weather_only"

    else:
        continue

    if window_end < start:
        continue

    condition = (
        (outages["begin_datetime"] >= start)
        & (outages["begin_datetime"] <= window_end)
    )

    matched = outages.loc[
        condition,
        ["outage_record_id", "incident_id", "begin_datetime"]
    ].copy()

    matched["storm_record_id"] = storm.storm_record_id
    matched["storm_id"] = storm.storm_id
    matched["window_type"] = window_type

    # Classify outage occurrence phase
    matched["association_type"] = "phase_unknown"

    if pd.notna(end):

        matched.loc[
            matched["begin_datetime"] <= end,
            "association_type"
        ] = "during_weather"

        matched.loc[
            matched["begin_datetime"] > end,
            "association_type"
        ] = "post_weather"

    matched["timeline_verification_status"] = (
        storm.timeline_verification_status
    )

    records.append(matched)

bridge = pd.concat(records, ignore_index=True)

# ==================================================
# STEP 3: FLAG AMBIGUOUS ASSOCIATIONS
# ==================================================

bridge["storm_match_count"] = (
    bridge.groupby("outage_record_id")["storm_record_id"]
    .transform("size")
    .astype("Int64")
)

bridge["ambiguous_association_flag"] = (
    bridge["storm_match_count"] > 1
)

bridge["association_status"] = "unverified_candidate"

# ==================================================
# STEP 4: VALIDATE RELATIONSHIPS
# ==================================================

assert not bridge.duplicated(
    ["outage_record_id", "storm_record_id"]
).any()

assert bridge["outage_record_id"].isin(
    outages["outage_record_id"]
).all()

assert bridge["storm_record_id"].isin(
    storms["storm_record_id"]
).all()

print("\n--- Bridge Table Validation ---")

print(f"Total associations: {len(bridge):,}")

print(
    f"Unique matched outages: "
    f"{bridge['outage_record_id'].nunique():,}"
)

print(
    f"Unique matched storms: "
    f"{bridge['storm_record_id'].nunique():,}"
)

print(
    f"Ambiguous outages: "
    f"{bridge.loc[bridge['ambiguous_association_flag'], 'outage_record_id'].nunique():,}"
)

print("\n--- Association Types ---")
print(bridge["association_type"].value_counts())

print("\n--- Window Types ---")
print(bridge["window_type"].value_counts())

# ==================================================
# STEP 5: SAVE BRIDGE TABLE
# ==================================================

output_path = SILVER_DIR / "bridge_outage_storm.parquet"

bridge.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, bridge)

print(f"\nTotal columns: {len(saved_df.columns)}")
print(f"Saved to: {output_path}")
print("Validation: PASSED")


