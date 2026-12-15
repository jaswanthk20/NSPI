"""Step 100: Clean the three January storm scenario reports from Bronze.

The reports contain modeled estimates, not observed outages or damages.
No source workbook is modified. Blank values remain null.
"""
from pathlib import Path
from collections import defaultdict
import math
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BRONZE = ROOT / 'data' / 'bronze' / 'bronze_remaining_workbook_cells.parquet'
SILVER = ROOT / 'data' / 'silver'

FILES = {
    '26-01-19 1046 2026-003 - Max Case WS Jan 19.xlsx':
        ('2026-003_1046', 'Max Case WS'),
    '26-01-19 1049 2026-003 - Half and Half WS Jan 19.xlsx':
        ('2026-003_1049', 'Half and Half WS'),
    '26-01-19 1052 2026-003 - Half and Half WS (up one band) Jan 19.xlsx':
        ('2026-003_1052', 'Half and Half WS (up one band)'),
}
SHEET = 'Summary Report'
WEATHER_HEADERS = {
    'A': 'Region', 'B': 'Wind Speed (kmh)', 'C': 'Wind Direction',
    'D': 'Wind Duration', 'E': 'Weather Type 1', 'F': 'Severity 1',
    'G': 'Weather Type 2', 'H': 'Severity 2',
    'J': 'Ground Soft/Normal/Hard or Frozen', 'K': 'Foliage / Season',
}
IMPACT_HEADERS = [
    'Region', 'Customers Out', 'PLT Person Hrs', 'Vegetation Person Hrs',
    'Transmission Person Hrs', 'Feeders Off', 'Branch-Lines Off',
    'Services', 'Conductor Spans', 'Transformers', 'Poles', 'Trees on Spans',
    'Transmission Structures',
]
METRICS = [
    'estimated_customers_out', 'estimated_plt_person_hours',
    'estimated_vegetation_person_hours', 'estimated_transmission_person_hours',
    'estimated_feeders_off', 'estimated_branch_lines_off', 'estimated_services',
    'estimated_conductor_spans', 'estimated_transformers', 'estimated_poles',
    'estimated_trees_on_spans', 'estimated_transmission_structures',
]
EXPECTED = {
    'silver_storm_scenario_metadata': 3,
    'silver_storm_scenario_weather': 24,
    'silver_storm_scenario_regional_impact': 12,
    'silver_storm_scenario_depot_impact': 90,
    'silver_storm_scenario_reported_totals': 3,
}


def text(value):
    return None if pd.isna(value) else (' '.join(str(value).split()) or None)


def number(value):
    value = text(value)
    if value is None:
        return None
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f'Non-finite numeric value: {value!r}')
    return result


def report_datetime(value):
    # openpyxl normally serializes this Excel date as datetime text in Bronze.
    # Also support an Excel serial number if a future ingestion preserves it.
    value = text(value)
    if value is None:
        return pd.NaT
    try:
        serial = float(value)
    except ValueError:
        return pd.to_datetime(value, errors='raise')
    return pd.to_datetime(serial, unit='D', origin='1899-12-30').round('s')


def clean(bronze):
    bronze = bronze.loc[bronze['workbook_group'].eq('storm_scenarios')].copy()
    assert set(bronze['source_file']) == set(FILES)
    assert set(bronze['source_sheet']) == {SHEET}
    assert not bronze.duplicated(['source_file', 'source_sheet', 'cell_coordinate']).any()
    assert not bronze['cached_error_flag'].any()
    assert not bronze['missing_cache_flag'].any()
    records = defaultdict(list)

    for filename, workbook in bronze.groupby('source_file', sort=True):
        scenario_id, scenario_name = FILES[filename]
        cells = dict(zip(workbook['cell_coordinate'], workbook['cached_value']))

        def get(row, col):
            return text(cells.get(f'{col}{row}'))

        def emit(table, row, data):
            records[table].append({
                'record_id': f'{scenario_id}|{row:03d}',
                'scenario_id': scenario_id,
                'source_file': filename,
                'source_sheet': SHEET,
                'source_row': row,
                **data,
            })

        # Validate source layout before extracting any values.
        assert all(get(6, c) == h for c, h in WEATHER_HEADERS.items()), filename
        for r in (18, 27):
            assert [get(r, c) for c in 'ABCDEFGHIJKLM'] == IMPACT_HEADERS, filename
        assert get(4, 'I') == '2026-003 - Expected', filename
        assert [get(r, 'A') for r in range(19, 24)] == [
            'West', 'Metro', 'Northeast', 'Cape Breton', 'Total'], filename
        assert all(get(r, 'A') for r in range(7, 15)), filename
        assert all(get(r, 'A') for r in range(28, 58)), filename

        # 1. Metadata. Scenario names distinguish files with the same internal title.
        # The meaning of the M1 timestamp and the scope of J7/K7 are unverified.
        emit('silver_storm_scenario_metadata', 1, {
            'storm_id': '2026-003',
            'scenario_name_from_filename': scenario_name,
            'report_title_raw': get(4, 'I'),
            'report_datetime_raw': get(1, 'M'),
            'report_datetime': report_datetime(get(1, 'M')),
            'report_datetime_verification_status': 'unverified',
        })

        # 2. Weather inputs. Preserve interval labels and units as text.
        # J7 and K7 are populated only on the first row; do not fill down.
        for r in range(7, 15):
            emit('silver_storm_scenario_weather', r, {
                'weather_region': get(r, 'A'),
                'wind_speed_band_kmh': get(r, 'B'),
                'wind_direction': get(r, 'C'),
                'wind_duration_raw': get(r, 'D'),
                'weather_type_1': get(r, 'E'),
                'severity_1_raw': get(r, 'F'),
                'weather_type_2': get(r, 'G'),
                'severity_2_raw': get(r, 'H'),
                'ground_condition_raw': get(r, 'J'),
                'foliage_season_raw': get(r, 'K'),
            })

        # 3. Predicted impacts. Do not round fractional model estimates.
        # Keep totals separate from geographic details to avoid double counting.
        for table, rows, location_field in [
            ('silver_storm_scenario_regional_impact', range(19, 23), 'region'),
            ('silver_storm_scenario_depot_impact', range(28, 58), 'depot_code'),
            ('silver_storm_scenario_reported_totals', [23], 'total_label'),
        ]:
            for r in rows:
                metrics = {name: number(get(r, c))
                           for c, name in zip('BCDEFGHIJKLM', METRICS)}
                emit(table, r, {
                    location_field: get(r, 'A'), **metrics,
                    'negative_estimate_flag': any(v is not None and v < 0 for v in metrics.values()),
                    'missing_estimate_flag': any(v is None for v in metrics.values()),
                })

    tables = {}
    assert set(records) == set(EXPECTED)
    for name, rows in records.items():
        df = pd.DataFrame(rows)
        for c in df.columns:
            if c == 'source_row':
                df[c] = df[c].astype('Int64')
            elif c == 'report_datetime':
                df[c] = pd.to_datetime(df[c], errors='raise')
            elif c in METRICS:
                df[c] = df[c].astype('Float64')
            elif c.endswith('_flag'):
                df[c] = df[c].astype('boolean')
            else:
                df[c] = df[c].astype('string')
        df.columns = pd.Index(df.columns.tolist(), dtype='object', name=None)
        assert len(df) == EXPECTED[name], name
        assert df['record_id'].notna().all() and df['record_id'].is_unique, name
        assert not df.duplicated(['source_file', 'source_sheet', 'source_row']).any(), name
        assert df['scenario_id'].nunique() == 3, name
        tables[name] = df

    for name, key in [
        ('silver_storm_scenario_weather', 'weather_region'),
        ('silver_storm_scenario_regional_impact', 'region'),
        ('silver_storm_scenario_depot_impact', 'depot_code'),
    ]:
        df = tables[name]
        assert df[key].notna().all(), name
        assert not df.duplicated(['scenario_id', key]).any(), name
    assert tables['silver_storm_scenario_metadata']['report_datetime'].notna().all()
    return tables


def main():
    tables = clean(pd.read_parquet(BRONZE))
    SILVER.mkdir(parents=True, exist_ok=True)
    print('\n--- Storm Scenario Silver Validation ---')
    for name, df in tables.items():
        path = SILVER / f'{name}.parquet'
        df.to_parquet(path, index=False, compression='snappy')
        saved = pd.read_parquet(path)
        saved.columns = pd.Index(saved.columns.tolist(), dtype='object', name=None)
        pd.testing.assert_frame_equal(saved, df)
        print(f'{name}: {len(saved):,} records, {len(saved.columns)} columns — PASSED')
    print(f'\nTotal tables created: {len(tables)}')
    print(f'Total records: {sum(len(df) for df in tables.values()):,}')
    print('Validation: PASSED')


if __name__ == '__main__':
    main()
