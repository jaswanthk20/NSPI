"""Optional local DuckDB catalog over the validated cleaned Parquet tables.

No rows are joined, copied, aggregated or forecast. All views expose existing
columns and preserve the source table grain. Rebuild if the project moves.
"""
from pathlib import Path
import duckdb
from validate_cleaned import EXPECTED

ROOT = Path(__file__).resolve().parents[1]
CLEANED = ROOT / "data" / "cleaned"
DATABASE = CLEANED / "nspi.duckdb"
SCHEMAS = {
    "historical": [
        "outages",
        "incident_etr",
        "storm_events"
    ],
    "network": [
        "feeder_snapshots"
    ],
    "operational": [
        "active_events",
        "infoview_export"
    ],
    "etr_strategy": [
        "etr_strategy_revisions",
        "etr_profile_inputs",
        "etr_matrix",
        "problem_code_priorities",
        "etr_dropdown_lists",
        "etr_dynamic_fields",
        "etr_business_rules"
    ],
    "restoration": [
        "projection_setup",
        "projection_crew_totals",
        "events_by_etr_profile",
        "restoration_projection_inputs",
        "restoration_daily_projections",
        "projection_reported_totals",
        "projection_depot_allocations",
        "projection_regional_allocations"
    ],
    "storm_scenarios": [
        "storm_scenario_metadata",
        "storm_scenario_weather",
        "storm_scenario_regional_impact",
        "storm_scenario_depot_impact",
        "storm_scenario_reported_totals"
    ]
}

def main():
    names = [name for tables in SCHEMAS.values() for name in tables]
    if len(names) != len(set(names)) or set(names) != set(EXPECTED):
        raise RuntimeError("Schema inventory does not match the cleaned release")
    missing = [name for name in names if not (CLEANED / f"{name}.parquet").is_file()]
    if missing:
        raise FileNotFoundError(f"Run cleaning first; missing tables: {missing}")
    with duckdb.connect(str(DATABASE)) as con:
        con.execute("BEGIN")
        try:
            for schema, tables in SCHEMAS.items():
                con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
                for name in tables:
                    path = (CLEANED / f"{name}.parquet").as_posix().replace("'", "''")
                    con.execute(f"""CREATE OR REPLACE VIEW "{schema}"."{name}" AS SELECT * FROM read_parquet('{path}')""")
                    expected_rows, expected_cols, _ = EXPECTED[name]
                    actual_rows = con.execute(f'SELECT count(*) FROM "{schema}"."{name}"').fetchone()[0]
                    actual_cols = len(con.execute(f'SELECT * FROM "{schema}"."{name}" LIMIT 0').description)
                    if (actual_rows, actual_cols) != (expected_rows, expected_cols):
                        raise ValueError(f"Unexpected shape for {schema}.{name}: {(actual_rows, actual_cols)}")
                    print(f"{schema}.{name}: {actual_rows:,} records, {actual_cols} columns")
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    print(f"Catalog created: {DATABASE}")
    print(f"Views validated: {len(names)}")

if __name__ == "__main__":
    main()
