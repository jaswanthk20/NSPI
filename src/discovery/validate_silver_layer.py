"""Final structural validation of the current NSPI Silver data-cleaning release.

Run from the NSPI project with Python. Does not modify any Parquet data.
"""
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / 'data' / 'silver'
DOCS_DIR = ROOT_DIR / 'docs'

# Expected record counts, column counts and keys from validated cleaning runs.
# These expectations are specific to the current source workbook versions.
EXPECTED = {
    'silver_outages': (155545, 28, ('outage_record_id',)),
    'silver_incident_etr': (298919, 16, ('etr_record_id',)),
    'silver_storm_events': (200, 36, ('storm_record_id',)),
    'bridge_outage_storm': (63935, 11, ('outage_record_id', 'storm_record_id')),
    'silver_feeder_snapshots': (1822, 26, ('feeder_snapshot_id',)),
    'dim_feeder': (480, 12, ('feeder_id',)),
    'bridge_outage_feeder': (155545, 13, ('outage_record_id',)),
    'silver_active_events': (603, 42, ('active_event_record_id',)),
    'silver_infoview_export': (45, 68, ('infoview_record_id',)),
    'silver_etr_strategy_revisions': (385, 17, ('record_id',)),
    'silver_etr_profile_inputs': (77, 18, ('record_id',)),
    'silver_etr_matrix': (54, 12, ('record_id',)),
    'silver_problem_code_priorities': (29, 9, ('record_id',)),
    'silver_etr_dropdown_lists': (35, 8, ('record_id',)),
    'silver_etr_dynamic_fields': (35, 6, ('record_id',)),
    'silver_etr_business_rules': (10, 6, ('record_id',)),
    'silver_scenario_plan_metadata': (2, 9, ('record_id',)),
    'silver_scenario_parameters': (8, 11, ('record_id',)),
    'silver_regional_scenarios': (40, 19, ('record_id',)),
    'silver_regional_crew_allocation': (40, 13, ('record_id',)),
    'silver_regional_crew_capacity': (10, 14, ('record_id',)),
    'silver_depot_breakdown': (280, 18, ('record_id',)),
    'silver_depot_allocation': (280, 27, ('record_id',)),
    'silver_depot_external_crew_inputs': (8, 10, ('record_id',)),
    'silver_scenario_weather': (64, 17, ('record_id',)),
    'silver_scenario_damage_predictions': (280, 22, ('record_id',)),
    'silver_scenario_restoration_targets': (64, 18, ('record_id',)),
    'silver_scenario_model_change_log': (8, 8, ('record_id',)),
    'silver_projection_setup': (3, 10, ('record_id',)),
    'silver_projection_crew_totals': (45, 11, ('record_id',)),
    'silver_events_by_etr_profile': (210, 18, ('record_id',)),
    'silver_restoration_projection_inputs': (84, 16, ('record_id',)),
    'silver_restoration_daily_projections': (252, 22, ('record_id',)),
    'silver_projection_reported_totals': (4, 9, ('record_id',)),
    'silver_projection_depot_allocations': (66, 10, ('record_id',)),
    'silver_projection_regional_allocations': (10, 11, ('record_id',)),
    'silver_storm_scenario_metadata': (3, 11, ('record_id',)),
    'silver_storm_scenario_weather': (24, 15, ('record_id',)),
    'silver_storm_scenario_regional_impact': (12, 20, ('record_id',)),
    'silver_storm_scenario_depot_impact': (90, 20, ('record_id',)),
    'silver_storm_scenario_reported_totals': (3, 20, ('record_id',)),
}

# Check existing structural links only, not the business validity of matches.
# The feeder bridge deliberately retains unresolved (null) feeder associations.
LINKS = [
    ('bridge_outage_storm', 'outage_record_id', 'silver_outages', 'outage_record_id', False),
    ('bridge_outage_storm', 'storm_record_id', 'silver_storm_events', 'storm_record_id', False),
    ('bridge_outage_feeder', 'outage_record_id', 'silver_outages', 'outage_record_id', False),
    ('bridge_outage_feeder', 'feeder_id', 'dim_feeder', 'feeder_id', True),
    ('bridge_outage_feeder', 'alternative_feeder_id', 'dim_feeder', 'feeder_id', True),
    ('dim_feeder', 'feeder_snapshot_id', 'silver_feeder_snapshots', 'feeder_snapshot_id', False),
]


def validate():
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    paths = {path.stem: path for path in SILVER_DIR.glob('*.parquet')}
    reports = []
    dictionary = []
    loaded = {}

    print('\n--- Final Silver Table Validation ---')
    for name, (expected_rows, expected_cols, keys) in EXPECTED.items():
        issues = []
        row_count = None
        col_count = None
        if name not in paths:
            issues.append('Missing Parquet file')
        else:
            try:
                df = pd.read_parquet(paths[name])
                loaded[name] = df
                row_count, col_count = df.shape
                if row_count != expected_rows:
                    issues.append(f'Expected {expected_rows} rows, found {row_count}')
                if col_count != expected_cols:
                    issues.append(f'Expected {expected_cols} columns, found {col_count}')
                if not df.columns.is_unique:
                    issues.append('Duplicate column names')
                else:
                    if not set(keys).issubset(df.columns):
                        issues.append('Missing key column(s)')
                    else:
                        key_df = df[list(keys)]
                        if key_df.isna().any().any() or any(
                            key_df[k].astype('string').str.strip().eq('').fillna(False).any()
                            for k in keys
                        ):
                            issues.append('Missing or blank primary key')
                        if key_df.duplicated().any():
                            issues.append('Duplicate primary key')
                    for col in ('source_file', 'source_sheet'):
                        if col in df and (df[col].isna().any() or df[col].astype('string').str.strip().eq('').fillna(False).any()):
                            issues.append(f'Missing {col} lineage')
                    if 'source_row' in df:
                        row = pd.to_numeric(df['source_row'], errors='coerce')
                        if row.isna().any() or not row.gt(0).all() or not row.mod(1).eq(0).all():
                            issues.append('Invalid source_row lineage')
                    for col in df.columns:
                        series = df[col]
                        missing = int(series.isna().sum())
                        dictionary.append({
                            'table_name': name,
                            'column_name': col,
                            'data_type': str(series.dtype),
                            'total_records': row_count,
                            'missing_records': missing,
                            'missing_pct': round(100 * missing / row_count, 2) if row_count else 0,
                            'distinct_values': int(series.nunique(dropna=True)),
                        })
            except Exception as exc:
                issues.append(f'Read/validation error: {type(exc).__name__}: {exc}')
        status = 'FAILED' if issues else 'PASSED'
        reports.append({
            'table_name': name, 'expected_records': expected_rows,
            'actual_records': row_count, 'expected_columns': expected_cols,
            'actual_columns': col_count, 'primary_key': ', '.join(keys),
            'status': status, 'issues': '; '.join(issues),
        })
        print(f'{name}: {row_count} records, {col_count} columns — {status}')
        for issue in issues:
            print(f'  {issue}')

    for name in sorted(set(paths) - set(EXPECTED)):
        reports.append({'table_name': name, 'status': 'FAILED', 'issues': 'Unexpected Parquet file; review current release inventory'})
        print(f'{name}: unexpected file — FAILED')

    print('\n--- Existing Bridge Integrity ---')
    link_reports = []
    for child, col, parent, parent_col, nullable in LINKS:
        issues = []
        if child not in loaded or parent not in loaded:
            issues.append('Missing or unreadable table')
        elif col not in loaded[child] or parent_col not in loaded[parent]:
            issues.append('Missing link column')
        else:
            values = loaded[child][col]
            target = loaded[parent][parent_col].dropna()
            if not nullable and values.isna().any():
                issues.append('Null required link')
            orphan_count = int((values.notna() & ~values.isin(target)).sum())
            if orphan_count:
                issues.append(f'{orphan_count} non-null orphan links')
        status = 'FAILED' if issues else 'PASSED'
        link_reports.append({'child_table': child, 'child_column': col,
                             'parent_table': parent, 'parent_column': parent_col,
                             'status': status, 'issues': '; '.join(issues)})
        print(f'{child}.{col} -> {parent}.{parent_col}: {status}')
        for issue in issues:
            print(f'  {issue}')

    report = pd.DataFrame(reports)
    links = pd.DataFrame(link_reports)
    report.to_csv(DOCS_DIR / 'silver_validation_report.csv', index=False)
    links.to_csv(DOCS_DIR / 'silver_link_validation_report.csv', index=False)
    passed = bool(report['status'].eq('PASSED').all() and links['status'].eq('PASSED').all())
    total_rows = sum(len(df) for df in loaded.values())
    total_cols = sum(len(df.columns) for df in loaded.values())

    print('\n--- Final Silver Layer Summary ---')
    print(f'Total tables: {len(loaded)}')
    print(f'Total records: {total_rows:,}')
    print(f'Total columns: {total_cols:,}')
    print(f'Tables passed: {int(report["status"].eq("PASSED").sum())}/{len(EXPECTED)}')
    print(f'Link checks passed: {int(links["status"].eq("PASSED").sum())}/{len(LINKS)}')
    if passed:
        dictionary_df = pd.DataFrame(dictionary)
        assert len(dictionary_df) == total_cols
        dictionary_df.to_csv(DOCS_DIR / 'data_dictionary.csv', index=False)
        print('Data dictionary regenerated.')
    else:
        print('Data dictionary not overwritten: review failed checks.')
    print(f'Validation reports saved to: {DOCS_DIR}')
    print(f'Validation: {"PASSED" if passed else "FAILED"}')
    return passed


if __name__ == '__main__':
    raise SystemExit(0 if validate() else 1)
