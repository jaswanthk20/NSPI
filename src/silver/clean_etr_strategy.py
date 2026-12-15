
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"
SILVER_DIR = ROOT_DIR / "data" / "silver"

bronze = pd.read_parquet(
    BRONZE_DIR / "bronze_etr_strategy_cells.parquet"
)

tables = {}

# ==================================================
# 1. REUSABLE CLEANING FUNCTIONS
# ==================================================

def grid(sheet):
    return bronze.loc[
        bronze["source_sheet"].eq(sheet)
    ].pivot(
        index="source_row",
        columns="source_column_letter",
        values="cached_value"
    )


def extract(sheet, rows, mapping):

    df = grid(sheet).loc[
        list(rows), list(mapping)
    ].rename(columns=mapping).reset_index()

    for column in mapping.values():
        df[column] = (
            df[column].astype("string")
            .str.strip()
            .replace("", pd.NA)
        )

    df["source_file"] = bronze["source_file"].iloc[0]
    df["source_sheet"] = sheet

    return df


def clean_profile(series):
    return (
        series.str.replace(r"\s+", " ", regex=True)
        .str.strip()
        .ffill()
    )


# ==================================================
# 2. ETR STRATEGY REVISIONS
# ==================================================

revision_config = {
    "K": (1, "2026-01-19 06:00"),
    "L": (2, "2026-01-19 10:00"),
    "M": (3, "2026-01-19 14:00"),
    "N": (4, "2026-01-19 19:00"),
    "O": (5, "2026-01-20 10:00")
}

revision_records = []

for column, (number, timestamp) in revision_config.items():

    df = extract(
        "ETR Summary",
        range(3, 80),
        {
            "A": "etr_profile",
            "B": "customer_band",
            "C": "cause_code",
            column: "etr_value_raw"
        }
    )

    df["etr_profile"] = clean_profile(df["etr_profile"])

    df["revision_number"] = number

    df["stated_implementation_datetime"] = (
        pd.Timestamp(timestamp)
    )

    df["revision_header_raw"] = (
        grid("ETR Summary").loc[2, column]
    )

    df["source_column_letter"] = column

    revision_records.append(df)

revisions = pd.concat(
    revision_records,
    ignore_index=True
)

values = revisions["etr_value_raw"]

elapsed = values.str.fullmatch(
    r"\d+(?:\.\d+)?\s*hours?\s*elapsed",
    case=False,
    na=False
)

default = values.str.upper().eq("DEFAULT").fillna(False)

fixed = values.str.match(
    r"^\d{4}-\d{2}-\d{2}",
    na=False
)

revisions["elapsed_hours"] = pd.to_numeric(
    values.where(elapsed).str.extract(
        r"^(\d+(?:\.\d+)?)",
        expand=False
    ),
    errors="coerce"
).astype("Float64")

revisions["fixed_etr_datetime"] = pd.to_datetime(
    values.where(fixed),
    format="mixed",
    errors="coerce"
)

revisions["etr_type"] = "unclassified"

revisions.loc[
    elapsed, "etr_type"
] = "elapsed_hours"

revisions.loc[
    default, "etr_type"
] = "default_instruction"

revisions.loc[
    revisions["fixed_etr_datetime"].notna(),
    "etr_type"
] = "fixed_datetime"

revisions["implementation_verification_status"] = (
    "header_stated_unverified"
)

revisions["strategy_revision_record_id"] = (
    "STR-2026-003-R"
    + revisions["revision_number"].astype("string")
    + "-"
    + revisions["source_row"].astype("string").str.zfill(3)
)

assert len(revisions) == 385

assert not revisions.duplicated([
    "etr_profile",
    "customer_band",
    "revision_number"
]).any()

assert revisions["etr_type"].value_counts().to_dict() == {
    "fixed_datetime": 266,
    "elapsed_hours": 98,
    "default_instruction": 21
}

tables["silver_etr_strategy_revisions"] = revisions

# ==================================================
# 3. ETR PROFILE INPUTS
# ==================================================

profiles = extract(
    "ETR Summary",
    range(3, 80),
    {
        "A": "etr_profile",
        "B": "customer_band",
        "C": "cause_code",
        "D": "customers_out",
        "E": "predicted_events",
        "F": "crews",
        "G": "crew_hours",
        "H": "duration_days",
        "I": "restoration_start_raw",
        "J": "math_etr_raw",
        "P": "event_count",
        "Q": "customer_count",
        "R": "comments"
    }
)

profiles["etr_profile"] = clean_profile(
    profiles["etr_profile"]
)

for column in [
    "customers_out",
    "predicted_events",
    "crews",
    "crew_hours",
    "duration_days",
    "event_count",
    "customer_count"
]:
    profiles[column] = pd.to_numeric(
        profiles[column],
        errors="raise"
    ).astype("Float64")

profiles["count_revision_status"] = "unverified"

assert not profiles.duplicated([
    "etr_profile",
    "customer_band"
]).any()

tables["silver_etr_profile_inputs"] = profiles

# ==================================================
# 4. LEGACY ETR MATRIX
# ==================================================

matrix = extract(
    "ETR Matrix",
    range(2, 56),
    {
        "A": "matrix_index_raw",
        "B": "region_class",
        "C": "priority",
        "D": "time_strategy_raw",
        "E": "etr_value_raw",
        "F": "errors_raw"
    }
)

matrix["priority"] = pd.to_numeric(
    matrix["priority"],
    errors="raise"
).astype("Int64")

matrix["etr_reference_error_flag"] = (
    matrix["etr_value_raw"].eq("#REF!")
)

matrix["usable_etr_flag"] = (
    matrix["etr_value_raw"].notna()
    & ~matrix["etr_reference_error_flag"].fillna(False)
)

assert matrix["etr_reference_error_flag"].sum() == 54

assert not matrix.duplicated([
    "region_class",
    "priority"
]).any()

tables["silver_etr_matrix"] = matrix

# ==================================================
# 5. PROBLEM CODE PRIORITIES
# ==================================================

priorities = extract(
    "Problem Code Priorities",
    range(3, 32),
    {
        "B": "problem_code",
        "C": "priority",
        "D": "abbreviation",
        "E": "will_not_auto_group_raw"
    }
)

priorities["priority"] = pd.to_numeric(
    priorities["priority"],
    errors="raise"
).astype("Int64")

priorities["will_not_auto_group"] = (
    priorities["will_not_auto_group_raw"]
    .str.lower()
    .map({"true": True, "false": False})
    .astype("boolean")
)

assert priorities["problem_code"].notna().all()

tables["silver_problem_code_priorities"] = priorities

# ==================================================
# 6. DROPDOWN REFERENCE VALUES
# ==================================================

dropdown_records = []

dropdown_mapping = {
    "A": "event_level",
    "B": "incident_cause_code",
    "C": "etr_strategy_type"
}

for column, category in dropdown_mapping.items():

    df = extract(
        "Drop Down Lists",
        range(2, 27),
        {column: "reference_value"}
    )

    df = df.dropna(subset=["reference_value"])

    df["reference_category"] = category
    df["source_column_letter"] = column

    df["reference_value"] = (
        df["reference_value"]
        .str.replace(r"\s+", " ", regex=True)
    )

    df["placeholder_flag"] = (
        df["reference_value"]
        .str.lower()
        .eq("choose an item")
    )

    dropdown_records.append(df)

dropdowns = pd.concat(
    dropdown_records,
    ignore_index=True
)

tables["silver_etr_dropdown_lists"] = dropdowns

# ==================================================
# 7. DYNAMIC FIELD MAPPINGS
# ==================================================

dynamic = extract(
    "Dynamic Fields",
    range(2, 37),
    {
        "A": "field_name",
        "B": "column_number"
    }
)

dynamic["column_number"] = pd.to_numeric(
    dynamic["column_number"],
    errors="raise"
).astype("Int64")

assert dynamic["field_name"].notna().all()

tables["silver_etr_dynamic_fields"] = dynamic

# ==================================================
# 8. OPERATIONAL BUSINESS RULES
# ==================================================

rules = extract(
    "Priority Rules Read Me",
    list(range(3, 8)) + list(range(11, 16)),
    {"A": "rule_description"}
)

rules["rule_category"] = "priority_rules"

rules.loc[
    rules["source_row"] >= 11,
    "rule_category"
] = "field_validation"

rules["rule_description"] = (
    rules["rule_description"]
    .str.replace(r"\s+", " ", regex=True)
    .str.strip()
)

assert rules["rule_description"].notna().all()

tables["silver_etr_business_rules"] = rules

# ==================================================
# 9. VALIDATE ALL TABLES
# ==================================================

expected_counts = {
    "silver_etr_strategy_revisions": 385,
    "silver_etr_profile_inputs": 77,
    "silver_etr_matrix": 54,
    "silver_problem_code_priorities": 29,
    "silver_etr_dropdown_lists": 35,
    "silver_etr_dynamic_fields": 35,
    "silver_etr_business_rules": 10
}

for table_name, df in tables.items():

    assert len(df) == expected_counts[table_name]
    assert not df.duplicated().any()

    df["record_id"] = (
        table_name.upper()
        + "-"
        + pd.Series(
            range(1, len(df) + 1),
            index=df.index
        ).astype("string").str.zfill(4)
    )

    assert df["record_id"].is_unique

    tables[table_name] = df.reset_index(drop=True)


# ==================================================
# 10. SAVE SILVER TABLES
# ==================================================

print("\n--- ETR Strategy Silver Validation ---")

for table_name, df in tables.items():

    # Standardize column metadata
    df = df.copy()
    df.columns = pd.Index(
        df.columns.tolist(),
        dtype="object",
        name=None
    )

    output_path = SILVER_DIR / f"{table_name}.parquet"

    df.to_parquet(
        output_path,
        index=False,
        compression="snappy"
    )

    saved = pd.read_parquet(output_path)

    saved.columns = pd.Index(
        saved.columns.tolist(),
        dtype="object",
        name=None
    )

    pd.testing.assert_frame_equal(saved, df)

    print(
        f"{table_name}: "
        f"{len(saved):,} records, "
        f"{len(saved.columns)} columns — PASSED"
    )

print(f"\nTotal tables created: {len(tables)}")
print(f"Total records: {sum(len(t) for t in tables.values()):,}")
print("Validation: PASSED")
