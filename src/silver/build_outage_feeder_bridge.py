
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"

outages = pd.read_parquet(
    SILVER_DIR / "silver_outages.parquet"
)

feeders = pd.read_parquet(
    SILVER_DIR / "dim_feeder.parquet"
)

# ==================================================
# STEP 1: PREPARE OUTAGE RECORDS
# ==================================================

bridge = outages[[
    "outage_record_id",
    "incident_id",
    "source",
    "feeder"
]].copy()

def normalize_code(series):
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace("", pd.NA)
    )

bridge["source_network_code"] = normalize_code(
    bridge["source"]
)

bridge["feeder_network_code"] = normalize_code(
    bridge["feeder"]
)

# ==================================================
# STEP 2: MATCH NETWORK IDENTIFIERS
# ==================================================

feeder_lookup = feeders.set_index(
    "network_code"
)["feeder_id"]

status_lookup = feeders.set_index(
    "network_code"
)["verification_status"]

bridge["feeder_id"] = (
    bridge["source_network_code"]
    .map(feeder_lookup)
    .astype("string")
)

bridge["alternative_feeder_id"] = (
    bridge["feeder_network_code"]
    .map(feeder_lookup)
    .astype("string")
)

bridge["match_status"] = (
    bridge["source_network_code"]
    .map(status_lookup)
    .astype("string")
    .fillna("unmatched_source")
)

bridge.loc[
    bridge["source_network_code"].isna(),
    "match_status"
] = "missing_source"

# ==================================================
# STEP 3: FLAG IDENTIFIER CONFLICTS
# ==================================================

bridge["identifier_difference_flag"] = (
    bridge["source_network_code"].notna()
    & bridge["feeder_network_code"].notna()
    & bridge["source_network_code"]
        .ne(bridge["feeder_network_code"])
        .fillna(False)
)

bridge["matched_identifier_conflict_flag"] = (
    bridge["feeder_id"].notna()
    & bridge["alternative_feeder_id"].notna()
    & bridge["identifier_difference_flag"]
)

bridge["alternative_only_flag"] = (
    bridge["feeder_id"].isna()
    & bridge["alternative_feeder_id"].notna()
)

bridge["association_status"] = "unverified_candidate"

bridge.loc[
    bridge["feeder_id"].isna(),
    "association_status"
] = "unresolved"

# ==================================================
# STEP 4: VALIDATION
# ==================================================

assert len(bridge) == len(outages)
assert bridge["outage_record_id"].is_unique

assert bridge["feeder_id"].dropna().isin(
    feeders["feeder_id"]
).all()

assert bridge["alternative_feeder_id"].dropna().isin(
    feeders["feeder_id"]
).all()

matched_count = bridge["feeder_id"].notna().sum()

assert matched_count == 154987

print("\n--- Outage-Feeder Bridge Validation ---")

print(f"Total outage records: {len(bridge):,}")
print(f"Matched records: {matched_count:,}")
print(f"Unmatched records: {len(bridge) - matched_count:,}")
print(f"Matching coverage: {matched_count / len(bridge):.2%}")

print("\n--- Match Status ---")
print(bridge["match_status"].value_counts())

print("\n--- Network Relationship Flags ---")

flags = [
    "identifier_difference_flag",
    "matched_identifier_conflict_flag",
    "alternative_only_flag"
]

for column in flags:
    print(f"{column}: {bridge[column].sum():,}")

# ==================================================
# STEP 5: SAVE BRIDGE TABLE
# ==================================================

output_path = SILVER_DIR / "bridge_outage_feeder.parquet"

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
