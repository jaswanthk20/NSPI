
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"

snapshots = pd.read_parquet(
    SILVER_DIR / "silver_feeder_snapshots.parquet"
)

# ==================================================
# STEP 1: SELECT ELIGIBLE NETWORK IDENTIFIERS
# ==================================================

eligible = snapshots.loc[
    ~snapshots["combined_network_code_flag"]
    & ~snapshots["repeated_hyphen_flag"]
].copy()

# ==================================================
# STEP 2: PRIORITIZE REFERENCE MATRICES
# ==================================================

eligible["reference_priority"] = (
    eligible["snapshot_type"]
    .eq("reference_matrix")
    .astype(int)
)

eligible = eligible.sort_values(
    [
        "network_code",
        "reference_priority",
        "snapshot_id"
    ],
    ascending=[True, False, False]
)

# Select one snapshot per network code
dim = eligible.drop_duplicates(
    subset=["network_code"],
    keep="first"
).copy()

# ==================================================
# STEP 3: ASSIGN VERIFICATION STATUS
# ==================================================

dim["verification_status"] = "reference_candidate"

dim.loc[
    dim["snapshot_type"].eq("storm_strategy_matrix"),
    "verification_status"
] = "strategy_only_unverified"

# ==================================================
# STEP 4: GENERATE PRIMARY KEY
# ==================================================

dim["feeder_id"] = "FDR-NET-" + dim["network_code"]

# Rename customers to emphasize snapshot-level values
dim = dim.rename(
    columns={"customers": "snapshot_customers"}
)

dim = dim[[
    "feeder_id",
    "network_code",
    "depot",
    "region",
    "etr_classification",
    "feeder_class",
    "snapshot_customers",
    "feeder_snapshot_id",
    "snapshot_id",
    "snapshot_date",
    "snapshot_type",
    "verification_status"
]].reset_index(drop=True)

# ==================================================
# STEP 5: VALIDATE DIMENSION
# ==================================================

assert dim["feeder_id"].is_unique
assert dim["feeder_id"].notna().all()
assert dim["network_code"].is_unique

assert dim["feeder_snapshot_id"].isin(
    snapshots["feeder_snapshot_id"]
).all()

assert len(dim) == 480

print("\n--- Feeder Dimension Validation ---")
print(f"Total feeders: {len(dim):,}")
print(f"Total columns: {len(dim.columns)}")
print(f"Unique primary keys: {dim['feeder_id'].nunique()}")

print("\n--- Verification Status ---")
print(dim["verification_status"].value_counts())

print("\n--- Selected Snapshots ---")
print(dim["snapshot_id"].value_counts())

print("\n--- Missing Values ---")
print(dim.isna().sum())

print("\n--- Strategy-Only Network Identifiers ---")

print(
    dim.loc[
        dim["verification_status"].eq(
            "strategy_only_unverified"
        ),
        ["network_code", "depot", "etr_classification"]
    ].to_string(index=False)
)

# ==================================================
# STEP 6: SAVE FEEDER DIMENSION
# ==================================================

output_path = SILVER_DIR / "dim_feeder.parquet"

dim.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, dim)

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
