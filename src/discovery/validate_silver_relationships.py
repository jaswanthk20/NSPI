
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"

outages = pd.read_parquet(
    SILVER_DIR / "silver_outages.parquet"
)

etr = pd.read_parquet(
    SILVER_DIR / "silver_incident_etr.parquet"
)

# Count records per incident in each table
outage_counts = outages.groupby("incident_id").size()
etr_counts = etr.groupby("incident_id").size()

# Compare at incident level
relationships = pd.concat(
    [
        outage_counts.rename("outage_count"),
        etr_counts.rename("etr_count")
    ],
    axis=1
).fillna(0).astype("Int64")

matched = relationships[
    (relationships["outage_count"] > 0)
    & (relationships["etr_count"] > 0)
]

# Relationship coverage
print("\n--- Silver Relationship Coverage ---")

print(f"Unique outage IDs: {len(outage_counts):,}")
print(f"Unique ETR IDs: {len(etr_counts):,}")
print(f"Matched incident IDs: {len(matched):,}")

print(
    "Outage-only IDs:",
    (relationships["etr_count"] == 0).sum()
)

print(
    "ETR-only IDs:",
    (relationships["outage_count"] == 0).sum()
)

# Relationship cardinality
o = matched["outage_count"]
e = matched["etr_count"]

print("\n--- Relationship Cardinality ---")

print("One-to-one:", ((o == 1) & (e == 1)).sum())
print("One-to-many:", ((o == 1) & (e > 1)).sum())
print("Many-to-one:", ((o > 1) & (e == 1)).sum())
print("Many-to-many:", ((o > 1) & (e > 1)).sum())

# Match rates
print("\n--- Match Rates ---")

print(
    f"Outage match rate: "
    f"{len(matched) / len(outage_counts):.2%}"
)

print(
    f"ETR match rate: "
    f"{len(matched) / len(etr_counts):.2%}"
)


# ==================================================
# ETR AVAILABILITY ASSESSMENT
# ==================================================

# Identify potentially usable ETR timestamps
etr["candidate_etr"] = etr["etr_datetime"].where(
    etr["etr_datetime"].notna()
    & ~etr["etr_placeholder_suspected_flag"]
    & ~etr["etr_before_2016_flag"]
)

# Summarize at incident level
availability = etr.groupby("incident_id").agg(
    total_etr_records=("etr_record_id", "size"),
    parseable_etrs=("etr_datetime", "count"),
    candidate_etrs=("candidate_etr", "count"),
    distinct_candidate_etrs=("candidate_etr", "nunique")
)

# Include all historical outage incidents
availability = availability.reindex(
    outage_counts.index
).fillna(0).astype("Int64")

# Classify ETR availability
availability["etr_status"] = "no_etr_record"

availability.loc[
    (availability["total_etr_records"] > 0)
    & (availability["parseable_etrs"] == 0),
    "etr_status"
] = "missing_or_invalid"

availability.loc[
    (availability["parseable_etrs"] > 0)
    & (availability["candidate_etrs"] == 0),
    "etr_status"
] = "suspected_placeholder_or_early_date"

availability.loc[
    availability["distinct_candidate_etrs"] == 1,
    "etr_status"
] = "single_candidate_etr"

availability.loc[
    availability["distinct_candidate_etrs"] > 1,
    "etr_status"
] = "multiple_candidate_etrs"

# Summarize availability
summary = availability["etr_status"].value_counts()

print("\n--- Historical ETR Availability ---")
print(summary)

candidate_count = (
    availability["candidate_etrs"] > 0
).sum()

print("\n--- Historical ETR Coverage ---")
print(f"Total outage incidents: {len(availability):,}")
print(f"Incidents with candidate ETRs: {candidate_count:,}")
print(f"Candidate ETR coverage: {candidate_count / len(availability):.2%}")

assert summary.sum() == len(outage_counts)

assert (
    availability["etr_status"] == "no_etr_record"
).sum() == 3076

print("\nValidation: PASSED")


# ==================================================
# HISTORICAL ETR ACCURACY BASELINE
# ==================================================

# Select one-to-one incident relationships
one_to_one_ids = matched.index[
    (matched["outage_count"] == 1)
    & (matched["etr_count"] == 1)
]


baseline = outages.loc[
    outages["incident_id"].isin(one_to_one_ids),
    ["incident_id", "begin_datetime", "restore_datetime"]
].merge(
    etr.loc[
        etr["incident_id"].isin(one_to_one_ids),
        ["incident_id", "candidate_etr"]
    ],
    on="incident_id",
    how="left",
    validate="one_to_one"
)

initial_count = len(baseline)

# Exclude missing or suspicious ETRs
baseline = baseline.dropna(subset=["candidate_etr"])
candidate_count = len(baseline)

# Require valid outage timestamps
baseline = baseline.dropna(
    subset=["begin_datetime", "restore_datetime"]
)

baseline = baseline[
    baseline["restore_datetime"] >= baseline["begin_datetime"]
]

valid_timestamp_count = len(baseline)

# Exclude ETRs preceding recorded outage beginning
baseline = baseline[
    baseline["candidate_etr"] >= baseline["begin_datetime"]
].copy()

# Calculate signed ETR error
baseline["etr_error_hours"] = (
    baseline["restore_datetime"]
    - baseline["candidate_etr"]
).dt.total_seconds() / 3600

# Calculate absolute error
baseline["absolute_error_hours"] = (
    baseline["etr_error_hours"].abs()
)

# Classify restoration performance
baseline["restoration_status"] = "on_time"

baseline.loc[
    baseline["etr_error_hours"] < 0,
    "restoration_status"
] = "early"

baseline.loc[
    baseline["etr_error_hours"] > 0,
    "restoration_status"
] = "late"

assert len(baseline) > 0
assert baseline["incident_id"].is_unique

print("\n--- Baseline Eligibility ---")
print(f"One-to-one incidents: {initial_count:,}")
print(f"With candidate ETR: {candidate_count:,}")
print(f"With valid outage timestamps: {valid_timestamp_count:,}")
print(f"ETR before outage beginning: {valid_timestamp_count - len(baseline):,}")
print(f"Eligible incidents: {len(baseline):,}")

print("\n--- Historical Restoration Performance ---")
print(baseline["restoration_status"].value_counts())

print("\n--- Restoration Performance (%) ---")
print(
    baseline["restoration_status"]
    .value_counts(normalize=True)
    .mul(100)
    .round(2)
)

print("\n--- Historical ETR Accuracy Metrics ---")

print(f"Mean signed error (hours): {baseline['etr_error_hours'].mean():.3f}")
print(f"Mean absolute error (hours): {baseline['absolute_error_hours'].mean():.3f}")
print(f"Median absolute error (hours): {baseline['absolute_error_hours'].median():.3f}")
print(f"90th percentile absolute error (hours): {baseline['absolute_error_hours'].quantile(0.90):.3f}")

attainment = (baseline["etr_error_hours"] <= 0).mean()

print(f"ETR attainment rate: {attainment:.2%}")

print("\nValidation: PASSED")


# ==================================================
# SEGMENTED ETR PERFORMANCE
# ==================================================

# Add outage characteristics
baseline = baseline.merge(
    outages.loc[
        outages["incident_id"].isin(baseline["incident_id"]),
        [
            "incident_id",
            "territory",
            "depot",
            "cea",
            "customer_interruptions"
        ]
    ],
    on="incident_id",
    how="left",
    validate="one_to_one"
)

# Derive outage year
baseline["year"] = baseline["begin_datetime"].dt.year

# Create customer impact categories
baseline["customer_impact_band"] = pd.cut(
    baseline["customer_interruptions"],
    bins=[-1, 0, 1, 10, 100, 1000, float("inf")],
    labels=[
        "0",
        "1",
        "2-10",
        "11-100",
        "101-1000",
        "1001+"
    ]
)

# Create attainment indicator
baseline["attained"] = (
    baseline["etr_error_hours"] <= 0
)

# Reusable performance summary function
def summarize_performance(column):

    summary = baseline.groupby(
        column,
        observed=True,
        dropna=False
    ).agg(
        incidents=("incident_id", "size"),
        mean_error=("etr_error_hours", "mean"),
        mae=("absolute_error_hours", "mean"),
        median_error=("absolute_error_hours", "median"),
        p90_error=(
            "absolute_error_hours",
            lambda x: x.quantile(0.90)
        ),
        attainment_pct=("attained", "mean")
    )

    summary["attainment_pct"] *= 100

    assert summary["incidents"].sum() == len(baseline)

    return summary.round(2)

# Generate segmented summaries
for column in [
    "year",
    "territory",
    "cea",
    "customer_impact_band"
]:

    print(f"\n--- ETR Performance by {column} ---")

    print(
        summarize_performance(column).to_string()
    )

assert len(baseline) == 147685
assert baseline["incident_id"].is_unique

print("\nValidation: PASSED")


# ==================================================
# STORM-ASSOCIATED ETR PERFORMANCE
# ==================================================

bridge = pd.read_parquet(
    SILVER_DIR / "bridge_outage_storm.parquet"
)

# Add outage record IDs to the existing baseline
baseline = baseline.merge(
    outages.loc[
        outages["incident_id"].isin(baseline["incident_id"]),
        ["incident_id", "outage_record_id"]
    ],
    on="incident_id",
    how="left",
    validate="one_to_one"
)

# Count candidate storms per outage
storm_counts = bridge.groupby("outage_record_id").size()

baseline["storm_match_count"] = (
    baseline["outage_record_id"]
    .map(storm_counts)
    .fillna(0)
    .astype("Int64")
)

# Retrieve association type for unambiguous matches
phase_lookup = bridge.loc[
    bridge["storm_match_count"] == 1
].set_index("outage_record_id")["association_type"]

baseline["storm_association_group"] = (
    baseline["outage_record_id"]
    .map(phase_lookup)
    .astype("string")
    .fillna("outside_available_windows")
)

# Classify ambiguous matches separately
baseline.loc[
    baseline["storm_match_count"] > 1,
    "storm_association_group"
] = "ambiguous_storm"

# Compare ETR performance
print("\n--- Storm Association Distribution ---")

print(
    baseline["storm_association_group"].value_counts()
)

print("\n--- ETR Performance by Storm Association ---")

print(
    summarize_performance(
        "storm_association_group"
    ).to_string()
)

assert len(baseline) == 147685
assert baseline["incident_id"].is_unique
assert baseline["outage_record_id"].is_unique
assert baseline["outage_record_id"].notna().all()

print(f"\nTotal eligible incidents: {len(baseline):,}")
print("Validation: PASSED")


# ==================================================
# INDIVIDUAL STORM ETR PERFORMANCE
# ==================================================

storms = pd.read_parquet(
    SILVER_DIR / "silver_storm_events.parquet"
)

# Select unambiguous storm associations
unique_matches = bridge.loc[
    bridge["storm_match_count"] == 1,
    ["outage_record_id", "storm_record_id"]
]

# Match eligible baseline incidents to storms
storm_baseline = baseline.merge(
    unique_matches,
    on="outage_record_id",
    how="inner",
    validate="one_to_one"
)

# Add storm information
storm_baseline = storm_baseline.merge(
    storms[[
        "storm_record_id",
        "storm_id",
        "storm_name",
        "timeline_incomplete_flag"
    ]],
    on="storm_record_id",
    how="left",
    validate="many_to_one"
)

# Calculate performance per storm
storm_performance = storm_baseline.groupby(
    ["storm_id", "storm_name"]
).agg(
    incidents=("incident_id", "size"),
    mean_error=("etr_error_hours", "mean"),
    mae=("absolute_error_hours", "mean"),
    median_error=("absolute_error_hours", "median"),
    p90_error=(
        "absolute_error_hours",
        lambda x: x.quantile(0.90)
    ),
    attainment_pct=("attained", "mean"),
    total_absolute_error=("absolute_error_hours", "sum")
).reset_index()

storm_performance["attainment_pct"] *= 100

print("\n--- Top 15 Storms by Total Absolute Error ---")

print(
    storm_performance.sort_values(
        "total_absolute_error",
        ascending=False
    ).head(15).round(2).to_string(index=False)
)

# Investigate priority storm events
priority_ids = [
    "2019-004",  # Dorian
    "2022-010",  # Fiona
    "2023-004"   # NS Wildfires
]

print("\n--- Priority Storm Performance ---")

print(
    storm_performance.loc[
        storm_performance["storm_id"].isin(priority_ids)
    ].round(2).to_string(index=False)
)

print("\n--- Priority Storm Timelines ---")

print(
    storms.loc[
        storms["storm_id"].isin(priority_ids),
        [
            "storm_id",
            "storm_name",
            "proposed_start_datetime",
            "proposed_end_datetime",
            "proposed_restoration_datetime"
        ]
    ].to_string(index=False)
)

# Validation
assert storm_baseline["incident_id"].is_unique

assert (
    storm_performance["incidents"].sum()
    == len(storm_baseline)
)

assert len(storm_baseline) == 58589

print("\n--- Individual Storm Analysis Validation ---")
print(f"Eligible incidents: {len(storm_baseline):,}")
print(f"Storms analyzed: {len(storm_performance)}")
print("Validation: PASSED")


# ==================================================
# MAJOR STORM ERROR CONTRIBUTION
# ==================================================

major_storm_ids = [
    "2019-004",
    "2022-010"
]

total_incidents = len(baseline)

total_absolute_error = (
    baseline["absolute_error_hours"].sum()
)

# Calculate contribution of individual storms
storm_performance["incident_share_pct"] = (
    storm_performance["incidents"]
    / total_incidents * 100
)

storm_performance["error_share_pct"] = (
    storm_performance["total_absolute_error"]
    / total_absolute_error * 100
)

print("\n--- Top 10 Storm Error Contributions ---")

print(
    storm_performance.sort_values(
        "error_share_pct",
        ascending=False
    )[[
        "storm_id",
        "storm_name",
        "incidents",
        "incident_share_pct",
        "error_share_pct"
    ]].head(10).round(2).to_string(index=False)
)

# Identify incidents associated with Fiona and Dorian
major_storm_baseline = storm_baseline.loc[
    storm_baseline["storm_id"].isin(major_storm_ids)
]

major_incident_ids = major_storm_baseline["incident_id"]

remaining_baseline = baseline.loc[
    ~baseline["incident_id"].isin(major_incident_ids)
]

major_error = (
    major_storm_baseline["absolute_error_hours"].sum()
)

print("\n--- Combined Fiona and Dorian Contribution ---")

print(f"Incidents: {len(major_storm_baseline):,}")
print(f"Incident share: {len(major_storm_baseline) / total_incidents:.2%}")
print(f"Total absolute error: {major_error:,.2f}")
print(f"Error share: {major_error / total_absolute_error:.2%}")

# Compare baseline performance
comparison = []

for label, dataset in [
    ("All eligible incidents", baseline),
    ("Fiona and Dorian only", major_storm_baseline),
    ("Excluding Fiona and Dorian", remaining_baseline)
]:

    comparison.append({
        "dataset": label,
        "incidents": len(dataset),
        "mean_error": dataset["etr_error_hours"].mean(),
        "mae": dataset["absolute_error_hours"].mean(),
        "median_error": dataset["absolute_error_hours"].median(),
        "p90_error": dataset["absolute_error_hours"].quantile(0.90),
        "attainment_pct": dataset["attained"].mean() * 100
    })

print("\n--- Baseline Sensitivity Analysis ---")

print(
    pd.DataFrame(comparison)
    .round(2)
    .to_string(index=False)
)

assert (
    len(major_storm_baseline)
    + len(remaining_baseline)
    == len(baseline)
)

print("\nValidation: PASSED")


# ==================================================
# FEEDER-LEVEL ETR PERFORMANCE
# ==================================================

feeder_bridge = pd.read_parquet(
    SILVER_DIR / "bridge_outage_feeder.parquet"
)

feeders = pd.read_parquet(
    SILVER_DIR / "dim_feeder.parquet"
)

# Connect baseline incidents to feeder identifiers
feeder_baseline = baseline.merge(
    feeder_bridge[[
        "outage_record_id",
        "feeder_id",
        "match_status",
        "matched_identifier_conflict_flag"
    ]],
    on="outage_record_id",
    how="left",
    validate="one_to_one"
)

# Add reference feeder attributes
feeder_baseline = feeder_baseline.merge(
    feeders[[
        "feeder_id",
        "network_code",
        "etr_classification",
        "feeder_class"
    ]],
    on="feeder_id",
    how="left",
    validate="many_to_one"
)

# ==================================================
# SELECT REFERENCE CANDIDATES WITHOUT CONFLICTS
# ==================================================

eligible_feeders = feeder_baseline.loc[
    feeder_baseline["match_status"].eq("reference_candidate")
    & ~feeder_baseline["matched_identifier_conflict_flag"]
].copy()

print("\n--- Feeder Analysis Eligibility ---")

print(f"Baseline incidents: {len(feeder_baseline):,}")
print(f"Eligible incidents: {len(eligible_feeders):,}")
print(
    f"Excluded incidents: "
    f"{len(feeder_baseline) - len(eligible_feeders):,}"
)

# ==================================================
# PERFORMANCE SUMMARY FUNCTION
# ==================================================

def feeder_performance(group_column):

    result = eligible_feeders.groupby(
        group_column,
        dropna=False
    ).agg(
        incidents=("incident_id", "size"),
        mean_error=("etr_error_hours", "mean"),
        mae=("absolute_error_hours", "mean"),
        median_error=("absolute_error_hours", "median"),
        p90_error=(
            "absolute_error_hours",
            lambda x: x.quantile(0.90)
        ),
        attainment_pct=("attained", "mean"),
        total_absolute_error=("absolute_error_hours", "sum")
    )

    result["attainment_pct"] *= 100

    return result.round(2)

# ==================================================
# COMPARE NETWORK CLASSIFICATIONS
# ==================================================

print("\n--- ETR Performance by ETR Classification ---")
print(feeder_performance("etr_classification").to_string())

print("\n--- ETR Performance by Feeder Class ---")
print(feeder_performance("feeder_class").to_string())

# ==================================================
# INDIVIDUAL FEEDER PERFORMANCE
# ==================================================

network_performance = feeder_performance("network_code")

# Minimum sample size for individual comparison
large_sample = network_performance.loc[
    network_performance["incidents"] >= 100
]

print("\n--- Top 15 Feeders by MAE ---")

print(
    large_sample.sort_values(
        "mae",
        ascending=False
    ).head(15).to_string()
)

print("\n--- Top 15 Feeders by Total Absolute Error ---")

print(
    network_performance.sort_values(
        "total_absolute_error",
        ascending=False
    ).head(15).to_string()
)

# ==================================================
# VALIDATION
# ==================================================

assert len(feeder_baseline) == len(baseline)
assert feeder_baseline["incident_id"].is_unique

assert (
    network_performance["incidents"].sum()
    == len(eligible_feeders)
)

print("\n--- Feeder Analysis Validation ---")
print(f"Feeders analyzed: {len(network_performance)}")
print(f"Feeders with 100+ incidents: {len(large_sample)}")
print("Validation: PASSED")


# ==================================================
# FEEDER CLASSIFICATION VS STORM ASSOCIATION
# ==================================================

classification_storm_performance = (
    eligible_feeders.groupby(
        [
            "etr_classification",
            "storm_association_group"
        ],
        observed=True
    ).agg(
        incidents=("incident_id", "size"),
        mean_error=("etr_error_hours", "mean"),
        mae=("absolute_error_hours", "mean"),
        median_error=("absolute_error_hours", "median"),
        p90_error=(
            "absolute_error_hours",
            lambda x: x.quantile(0.90)
        ),
        attainment_pct=("attained", "mean")
    )
)

classification_storm_performance["attainment_pct"] *= 100

print("\n--- ETR Performance by Classification and Storm Association ---")

print(
    classification_storm_performance
    .round(2)
    .to_string()
)

# ==================================================
# COMPARE MAE ACROSS STORM CONDITIONS
# ==================================================

mae_comparison = classification_storm_performance[
    "mae"
].unstack()

print("\n--- MAE Comparison by Network Classification ---")
print(mae_comparison.round(2).to_string())

# Compare weather-window errors with outside-window errors
mae_comparison["weather_error_multiplier"] = (
    mae_comparison["during_weather"]
    / mae_comparison["outside_available_windows"]
)

print("\n--- Weather Window Error Multiplier ---")

print(
    mae_comparison["weather_error_multiplier"]
    .sort_values(ascending=False)
    .round(2)
    .to_string()
)

# ==================================================
# INCIDENT DISTRIBUTION
# ==================================================

incident_distribution = pd.crosstab(
    eligible_feeders["etr_classification"],
    eligible_feeders["storm_association_group"]
)

print("\n--- Incident Counts by Classification ---")
print(incident_distribution.to_string())

incident_percentage = (
    incident_distribution.div(
        incident_distribution.sum(axis=1),
        axis=0
    ) * 100
)

print("\n--- Incident Distribution by Classification (%) ---")
print(incident_percentage.round(2).to_string())

# ==================================================
# VALIDATION
# ==================================================

assert (
    classification_storm_performance["incidents"].sum()
    == len(eligible_feeders)
)

assert eligible_feeders["incident_id"].is_unique

print("\n--- Classification-Storm Analysis Validation ---")
print(f"Eligible incidents: {len(eligible_feeders):,}")
print("Validation: PASSED")
