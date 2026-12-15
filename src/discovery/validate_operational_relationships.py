
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"

outages = pd.read_parquet(
    SILVER_DIR / "silver_outages.parquet"
)

active = pd.read_parquet(
    SILVER_DIR / "silver_active_events.parquet"
)

infoview = pd.read_parquet(
    SILVER_DIR / "silver_infoview_export.parquet"
)

# ==================================================
# STEP 1: PREPARE COMMON OPERATIONAL SCHEMA
# ==================================================

active_obs = active[[
    "active_event_record_id",
    "incident_id",
    "snapshot_id",
    "begin_datetime",
    "feeder",
    "inferred_reporting_datetime"
]].rename(columns={
    "active_event_record_id": "observation_id",
    "inferred_reporting_datetime": "observation_datetime"
})

active_obs["observation_type"] = "active_event"

infoview_obs = infoview[[
    "infoview_record_id",
    "incident_id",
    "snapshot_id",
    "begin_datetime",
    "feeder",
    "inferred_reporting_from_duration"
]].rename(columns={
    "infoview_record_id": "observation_id",
    "inferred_reporting_from_duration": "observation_datetime"
})

infoview_obs["observation_type"] = "infoview"

observations = pd.concat(
    [active_obs, infoview_obs],
    ignore_index=True
)

assert len(observations) == 648
assert observations["observation_id"].is_unique

# ==================================================
# STEP 2: INVESTIGATE HISTORICAL MATCH CARDINALITY
# ==================================================

historical_counts = (
    outages.groupby("incident_id").size()
)

observations["historical_record_count"] = (
    observations["incident_id"]
    .map(historical_counts)
    .fillna(0)
    .astype("Int64")
)

observations["match_status"] = "unmatched"

observations.loc[
    observations["historical_record_count"] == 1,
    "match_status"
] = "single_historical_record"

observations.loc[
    observations["historical_record_count"] > 1,
    "match_status"
] = "multiple_historical_records"

print("\n--- Operational Historical Match Coverage ---")

print(
    pd.crosstab(
        observations["snapshot_id"],
        observations["match_status"]
    ).to_string()
)

# ==================================================
# STEP 3: CONNECT UNAMBIGUOUS HISTORICAL RECORDS
# ==================================================

unique_historical = outages.loc[
    ~outages["incident_id"].duplicated(keep=False),
    [
        "incident_id",
        "outage_record_id",
        "begin_datetime",
        "restore_datetime",
        "feeder"
    ]
].rename(columns={
    "begin_datetime": "historical_begin_datetime",
    "restore_datetime": "historical_restore_datetime",
    "feeder": "historical_feeder"
})

linked = observations.merge(
    unique_historical,
    on="incident_id",
    how="left",
    validate="many_to_one"
)

assert len(linked) == len(observations)
assert linked["observation_id"].is_unique

# ==================================================
# STEP 4: VALIDATE TIMESTAMP CONSISTENCY
# ==================================================

linked["begin_difference_minutes"] = (
    linked["begin_datetime"]
    - linked["historical_begin_datetime"]
).dt.total_seconds() / 60

linked["candidate_remaining_hours"] = (
    linked["historical_restore_datetime"]
    - linked["observation_datetime"]
).dt.total_seconds() / 3600

linked["restore_before_observation_flag"] = (
    linked["candidate_remaining_hours"] < 0
)

linked["begin_mismatch_flag"] = (
    linked["begin_difference_minutes"].abs() > 5
)

# ==================================================
# STEP 5: VALIDATE FEEDER CONSISTENCY
# ==================================================

operational_feeder = (
    linked["feeder"]
    .astype("string")
    .str.strip()
    .str.upper()
)

historical_feeder = (
    linked["historical_feeder"]
    .astype("string")
    .str.strip()
    .str.upper()
)

linked["feeder_comparable_flag"] = (
    operational_feeder.notna()
    & historical_feeder.notna()
)

linked["feeder_mismatch_flag"] = (
    linked["feeder_comparable_flag"]
    & operational_feeder.ne(
        historical_feeder
    ).fillna(False)
)

# ==================================================
# STEP 6: IDENTIFY PROVISIONAL OUTCOME CANDIDATES
# ==================================================

eligible = (
    linked["historical_record_count"].eq(1)
    & linked["historical_restore_datetime"].notna()
    & linked["historical_begin_datetime"].notna()
    & linked["begin_difference_minutes"].abs().le(5)
    & linked["candidate_remaining_hours"].ge(0)
    & linked["historical_restore_datetime"].ge(
        linked["historical_begin_datetime"]
    )
    & linked["feeder_comparable_flag"]
    & ~linked["feeder_mismatch_flag"]
)

linked["outcome_candidate_flag"] = eligible.fillna(False)

# ==================================================
# STEP 7: SUMMARIZE MATCH QUALITY
# ==================================================

print("\n--- Operational Outcome Quality ---")

quality_summary = linked.groupby("snapshot_id").agg(
    observations=("observation_id", "size"),
    historical_matches=("outage_record_id", "count"),
    begin_mismatches=("begin_mismatch_flag", "sum"),
    restore_before_observation=(
        "restore_before_observation_flag", "sum"
    ),
    feeder_mismatches=("feeder_mismatch_flag", "sum"),
    candidate_outcomes=("outcome_candidate_flag", "sum")
)

print(quality_summary.to_string())

matched = linked.loc[
    linked["historical_record_count"].eq(1)
]

print("\n--- Historical Begin Time Differences (Minutes) ---")

print(
    matched["begin_difference_minutes"]
    .describe().round(3).to_string()
)

candidates = linked.loc[
    linked["outcome_candidate_flag"]
]

print("\n--- Candidate Remaining Restoration Hours ---")

print(
    candidates.groupby("snapshot_id")[
        "candidate_remaining_hours"
    ].describe().round(3).to_string()
)

# ==================================================
# FINAL VALIDATION
# ==================================================

assert len(linked) == 648
assert linked["observation_id"].is_unique

assert (
    candidates["candidate_remaining_hours"] >= 0
).all()

print("\n--- Operational Relationship Validation ---")

print(f"Total observations: {len(linked):,}")

print(
    f"Provisional outcome candidates: "
    f"{len(candidates):,}"
)

print(
    f"Unresolved observations: "
    f"{len(linked) - len(candidates):,}"
)

print(f"Candidate coverage: {len(candidates) / len(linked):.2%}")

print("Validation: PASSED")


# ==================================================
# STEP 8: ASSESS OUTCOME COVERAGE
# ==================================================

print("\n--- Operational Training Data Readiness ---")

print(f"Total observations: {len(linked):,}")

print(
    f"Distinct incidents with candidate outcomes: "
    f"{candidates['incident_id'].nunique():,}"
)

print(
    f"Repeated candidate observations: "
    f"{len(candidates) - candidates['incident_id'].nunique():,}"
)

print("\n--- Unresolved Outcome Categories ---")

unresolved = linked.loc[
    ~linked["outcome_candidate_flag"]
]

print(
    unresolved.groupby([
        "snapshot_id",
        "match_status"
    ]).size().to_string()
)

# ==================================================
# STEP 9: INVESTIGATE MATCHED BUT EXCLUDED RECORDS
# ==================================================

excluded_matches = unresolved.loc[
    unresolved["historical_record_count"].eq(1)
]

print("\n--- Excluded Historical Matches ---")

print(
    excluded_matches[[
        "incident_id",
        "snapshot_id",
        "begin_difference_minutes",
        "candidate_remaining_hours",
        "begin_mismatch_flag",
        "feeder_mismatch_flag",
        "restore_before_observation_flag"
    ]].to_string(index=False)
)

# ==================================================
# STEP 10: ESTABLISH INFOVIEW ETR BENCHMARK
# ==================================================

infoview_candidates = candidates.loc[
    candidates["observation_type"].eq("infoview")
].copy()

benchmark = infoview_candidates.merge(
    infoview[[
        "infoview_record_id",
        "etr_datetime",
        "remaining_time_hours",
        "outage_status",
        "crew_present_flag",
        "device"
    ]],
    left_on="observation_id",
    right_on="infoview_record_id",
    how="left",
    validate="one_to_one"
)

benchmark["predicted_remaining_hours"] = (
    benchmark["etr_datetime"]
    - benchmark["observation_datetime"]
).dt.total_seconds() / 3600

benchmark["etr_error_hours"] = (
    benchmark["candidate_remaining_hours"]
    - benchmark["predicted_remaining_hours"]
)

benchmark["absolute_error_hours"] = (
    benchmark["etr_error_hours"].abs()
)

benchmark["attained"] = (
    benchmark["etr_error_hours"] <= 0
)

# ==================================================
# STEP 11: CALCULATE BENCHMARK METRICS
# ==================================================

print("\n--- Infoview ETR Benchmark ---")

print(f"Eligible observations: {len(benchmark)}")

print(
    f"Mean predicted remaining hours: "
    f"{benchmark['predicted_remaining_hours'].mean():.3f}"
)

print(
    f"Mean candidate actual remaining hours: "
    f"{benchmark['candidate_remaining_hours'].mean():.3f}"
)

print(
    f"Mean signed error: "
    f"{benchmark['etr_error_hours'].mean():.3f}"
)

print(
    f"Mean absolute error: "
    f"{benchmark['absolute_error_hours'].mean():.3f}"
)

print(
    f"Median absolute error: "
    f"{benchmark['absolute_error_hours'].median():.3f}"
)

print(
    f"90th percentile absolute error: "
    f"{benchmark['absolute_error_hours'].quantile(0.90):.3f}"
)

print(
    f"ETR attainment rate: "
    f"{benchmark['attained'].mean():.2%}"
)

# ==================================================
# STEP 12: PERFORMANCE BY OUTAGE STATUS
# ==================================================

status_performance = benchmark.groupby(
    "outage_status"
).agg(
    incidents=("incident_id", "size"),
    predicted_hours=("predicted_remaining_hours", "mean"),
    candidate_actual_hours=("candidate_remaining_hours", "mean"),
    mean_error=("etr_error_hours", "mean"),
    mae=("absolute_error_hours", "mean"),
    attainment_pct=("attained", "mean")
)

status_performance["attainment_pct"] *= 100

print("\n--- Infoview ETR Performance by Status ---")
print(status_performance.round(3).to_string())

# ==================================================
# FINAL VALIDATION
# ==================================================

assert len(benchmark) == 33
assert len(excluded_matches) == 10
assert benchmark["observation_id"].is_unique
assert benchmark["etr_datetime"].notna().all()

assert benchmark["etr_error_hours"].notna().all()

assert (
    status_performance["incidents"].sum()
    == len(benchmark)
)

print("\n--- Operational Readiness Validation ---")
print("Validation: PASSED")
