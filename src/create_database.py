"""Create logical DuckDB schemas and views over local cleaned Parquet files."""
from pathlib import Path
import duckdb
from validate_cleaned import EXPECTED, validate

ROOT = Path(__file__).resolve().parents[1]
CLEANED = ROOT / 'data' / 'cleaned'
DATABASE = CLEANED / 'nspi.duckdb'
SCHEMAS = {'historical': ['outages', 'incident_etr', 'storm_events'], 'network': ['feeder_snapshots'], 'operational': ['active_events', 'infoview_export'], 'etr_strategy': ['etr_strategy_revisions', 'etr_profile_inputs', 'etr_matrix', 'problem_code_priorities', 'etr_dropdown_lists', 'etr_dynamic_fields', 'etr_business_rules'], 'restoration': ['projection_setup', 'projection_crew_totals', 'events_by_etr_profile', 'restoration_projection_inputs', 'restoration_daily_projections', 'projection_reported_totals', 'projection_depot_allocations', 'projection_regional_allocations'], 'storm_scenarios': ['storm_scenario_metadata', 'storm_scenario_weather', 'storm_scenario_regional_impact', 'storm_scenario_depot_impact', 'storm_scenario_reported_totals']}


def main():
    names = [name for tables in SCHEMAS.values() for name in tables]
    if len(names) != len(set(names)) or set(names) != set(EXPECTED):
        raise RuntimeError('Catalog inventory differs from validation inventory')
    if not validate():
        raise RuntimeError('Validate the cleaned release before building the catalog')
    with duckdb.connect(str(DATABASE)) as con:
        con.execute('BEGIN TRANSACTION')
        try:
            for schema, tables in SCHEMAS.items():
                con.execute(f'CREATE SCHEMA IF NOT EXISTS "{schema}"')
                for name in tables:
                    path = (CLEANED / f'{name}.parquet').as_posix().replace("'", "''")
                    qualified = f'"{schema}"."{name}"'
                    con.execute(f"CREATE OR REPLACE VIEW {qualified} AS SELECT * FROM read_parquet('{path}')")
                    rows = con.execute(f'SELECT COUNT(*) FROM {qualified}').fetchone()[0]
                    cols = len(con.execute(f'SELECT * FROM {qualified} LIMIT 0').description)
                    if (rows, cols) != EXPECTED[name][:2]:
                        raise RuntimeError(f'Unexpected shape: {qualified}: {(rows, cols)}')
                    print(f'{schema}.{name}: {rows:,} rows, {cols} columns — PASSED')
            count = con.execute("SELECT count(*) FROM information_schema.views WHERE table_schema IN (" + ','.join("'" + x + "'" for x in SCHEMAS) + ")").fetchone()[0]
            if count != len(names):
                raise RuntimeError(f'Unexpected view inventory: {count}')
            con.execute('COMMIT')
        except Exception:
            con.execute('ROLLBACK')
            raise
    print(f'Catalog: {DATABASE}')
    print(f'Views validated: {len(names)}/{len(names)}')


if __name__ == '__main__':
    main()
