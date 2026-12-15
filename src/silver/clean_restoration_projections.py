"""Clean operational projection worksheets from the Step 97 Bronze table."""
from pathlib import Path
from collections import defaultdict
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
BRONZE = ROOT / 'data' / 'bronze' / 'bronze_remaining_workbook_cells.parquet'
SILVER = ROOT / 'data' / 'silver'

FILES = {
    '2026-003 Events by ETR 2026-01-18 0900.xlsx': '2026-01-18_0900',
    'Events by ETR 2025.12.04 1600 All Events.xlsx': '2025-12-04_1600',
    'Events by ETR 2025.12.04 1700 All Events.xlsx': '2025-12-04_1700',
}


def text(value):
    return None if pd.isna(value) else (' '.join(str(value).split()) or None)


def number(value):
    value = text(value)
    return None if value is None else float(value)


def date(value):
    value = text(value)
    return pd.NaT if value is None else pd.to_datetime(value, errors='raise')


def letter(n):
    result = ''
    while n:
        n, remainder = divmod(n - 1, 26)
        result = chr(65 + remainder) + result
    return result


def clean(bronze):
    bronze = bronze.loc[bronze['workbook_group'].eq('operational_projections')].copy()
    assert set(bronze['source_file']) == set(FILES)
    assert not bronze.duplicated(['source_file', 'source_sheet', 'cell_coordinate']).any()
    records = defaultdict(list)
    for filename, workbook in bronze.groupby('source_file', sort=True):
        snapshot_id = FILES[filename]  # filename label, not verified reporting time
        sheets = {s: dict(zip(g['cell_coordinate'], g['cached_value']))
                  for s, g in workbook.groupby('source_sheet')}

        def get(sheet, row, col):
            return text(sheets[sheet].get(f'{col}{row}'))

        def num(sheet, row, col):
            return number(get(sheet, row, col))

        def emit(table, sheet, row, data, suffix=''):
            records[table].append({
                'record_id': f'{snapshot_id}|{sheet}|{row}|{suffix}',
                'source_file': filename, 'source_sheet': sheet,
                'source_row': row, 'snapshot_id': snapshot_id, **data
            })

        # 1. Setup inputs and regional crew totals.
        s = 'Set-Up'
        assert [get(s, r, 'B') for r in range(3, 7)] == [
            'Start Time', 'Daily Start Hour', 'Daily End Hour', 'Hours Per Event']
        emit('silver_projection_setup', s, 3, {
            'analysis_start_datetime': date(get(s, 3, 'C')),
            'daily_start_hour': num(s, 4, 'C'),
            'daily_end_hour': num(s, 5, 'C'),
            'hours_per_event': num(s, 6, 'C'),
        })
        for r in [11, 12, 13, 14, 16]:
            region = get(s, r, 'B')
            assert region is not None
            for day, c in enumerate('CDE', 1):
                assert get(s, 10, c) == f'Day {day}'
                emit('silver_projection_crew_totals', s, r, {
                    'region': region, 'row_scope': 'total' if r == 16 else 'region',
                    'projection_day': day, 'crews': num(s, r, c),
                    'source_column_letter': c,
                }, str(day))

        # 2. Observed workbook aggregates. Preserve No Events as an explicit status.
        s = 'Events By ETR'
        assert [get(s, 1, c) for c in 'ABCDEFHIJ'] == [
            'ETR Profile', 'Region', 'Type', 'Customer Band', 'Events', 'CI', 'CHI',
            'Average Event Duration (Hrs)', 'Average Customer Duration (Hrs)']
        profile = None
        for r in range(2, 72):
            profile = get(s, r, 'A') or profile
            band = get(s, r, 'D')
            assert profile and band
            metrics = [get(s, r, c) for c in 'HIJ']
            emit('silver_events_by_etr_profile', s, r, {
                'etr_profile': profile, 'region': get(s, r, 'B'),
                'network_type': get(s, r, 'C'), 'customer_band': band,
                'events': num(s, r, 'E'), 'ci': num(s, r, 'F'),
                'chi': None if metrics[0] == 'No Events' else number(metrics[0]),
                'average_event_duration_hours': None if metrics[1] == 'No Events' else number(metrics[1]),
                'average_customer_duration_hours': None if metrics[2] == 'No Events' else number(metrics[2]),
                'chi_no_events_flag': metrics[0] == 'No Events',
                'event_duration_no_events_flag': metrics[1] == 'No Events',
                'customer_duration_no_events_flag': metrics[2] == 'No Events',
            })
        if get(s, 72, 'E') is not None or get(s, 72, 'F') is not None:
            emit('silver_projection_reported_totals', s, 72, {
                'events': num(s, 72, 'E'), 'ci': num(s, 72, 'F'), 'row_scope': 'total'})

        # 3. Projection inputs and three daily projection blocks.
        s = 'Restoration Proj.'
        assert [get(s, 7, c) for c in 'ABCDEF'] == [
            'ETR Profile', 'Region', 'Crew', 'Customer Band', 'Events', 'CI']
        nested = get(s, 7, 'G') == 'Nested Events Factor'
        offset = 3 if nested else 0
        assert get(s, 7, letter(7 + offset)) == 'Start Time'
        profile = None
        for r in range(8, 36):
            profile = get(s, r, 'A') or profile
            region, band = get(s, r, 'B'), get(s, r, 'D')
            assert profile and region and band
            emit('silver_restoration_projection_inputs', s, r, {
                'etr_profile': profile, 'region': region, 'customer_band': band,
                'initial_crews': num(s, r, 'C'), 'events': num(s, r, 'E'),
                'ci': num(s, r, 'F'), 'nested_fields_available_flag': nested,
                'nested_events_factor': num(s, r, 'G') if nested else None,
                'nested_events': num(s, r, 'H') if nested else None,
                'projected_events': num(s, r, 'I') if nested else None,
            })
            for day in range(1, 4):
                start = 7 + offset + 10*(day-1)
                cols = [letter(start + i) for i in range(8)]
                expected = ['Start Time','End Time','Hours','Crew Hours Available',
                            'Crew Hours Required','Crew Hours Remaining','Events Remaining','Next Start']
                assert [get(s, 7, c) for c in cols] == expected
                start_time, end_time = [date(get(s, r, c)) for c in cols[:2]]
                next_start = date(get(s, r, cols[7]))
                crews = num(s, r, 'C' if day == 1 else letter(start-2))
                # In the December layout Day 1 projected events are a separate field.
                events = num(s, r, ('I' if nested else 'E') if day == 1 else letter(start-1))
                emit('silver_restoration_daily_projections', s, r, {
                    'etr_profile': profile, 'region': region, 'customer_band': band,
                    'projection_day': day, 'source_column_letter': cols[0],
                    'crews': crews, 'events_at_start': events,
                    'start_datetime': start_time, 'end_datetime': end_time,
                    'hours': num(s, r, cols[2]),
                    'crew_hours_available': num(s, r, cols[3]),
                    'crew_hours_required': num(s, r, cols[4]),
                    'crew_hours_remaining': num(s, r, cols[5]),
                    'events_remaining': num(s, r, cols[6]),
                    'next_start_datetime': next_start,
                    'end_before_start_flag': None if pd.isna(start_time) or pd.isna(end_time) else end_time < start_time,
                }, str(day))
        if get(s, 36, 'E') is not None or get(s, 36, 'F') is not None:
            emit('silver_projection_reported_totals', s, 36, {
                'events': num(s, 36, 'E'), 'ci': num(s, 36, 'F'), 'row_scope': 'total'})

        # 4. Supplemental internal/external allocations; keep source region names.
        if 'Sheet1' in sheets:
            s = 'Sheet1'
            assert [get(s, 1, c) for c in 'ABCD'] == ['Region','Depot','Internal','External']
            for r in range(2, 35):
                assert get(s, r, 'B') is not None
                emit('silver_projection_depot_allocations', s, r, {
                    'region_raw': get(s, r, 'A'), 'depot': get(s, r, 'B'),
                    'internal': num(s, r, 'C'), 'external': num(s, r, 'D')})
        if 'Sheet2' in sheets:
            s = 'Sheet2'
            assert [get(s, 3, c) for c in 'ABC'] == ['Row Labels','Sum of Internal','Sum of External']
            for r in range(4, 9):
                emit('silver_projection_regional_allocations', s, r, {
                    'region_raw': get(s, r, 'A'), 'row_scope': 'total' if r == 8 else 'region',
                    'internal': num(s, r, 'B'), 'external': num(s, r, 'C'),
                    'unlabelled_total_raw': get(s, r, 'D')})

    expected_counts = {
        'silver_projection_setup': 3,
        'silver_projection_crew_totals': 45,
        'silver_events_by_etr_profile': 210,
        'silver_restoration_projection_inputs': 84,
        'silver_restoration_daily_projections': 252,
        'silver_projection_reported_totals': 4,
        'silver_projection_depot_allocations': 66,
        'silver_projection_regional_allocations': 10,
    }
    assert set(records) == set(expected_counts)
    tables = {}
    string_names = {'record_id','source_file','source_sheet','snapshot_id','region',
                    'row_scope','source_column_letter','etr_profile','network_type',
                    'customer_band','region_raw','depot','unlabelled_total_raw'}
    for name, rows in records.items():
        df = pd.DataFrame(rows)
        assert len(df) == expected_counts[name], name
        assert df['record_id'].is_unique, name
        for c in df.columns:
            if c in string_names:
                df[c] = df[c].astype('string')
            elif c.endswith('_datetime'):
                df[c] = pd.to_datetime(df[c], errors='raise')
            elif c.endswith('_flag'):
                df[c] = df[c].astype('boolean')
            elif c in {'source_row','projection_day'}:
                df[c] = df[c].astype('Int64')
            else:
                df[c] = pd.to_numeric(df[c], errors='raise').astype('Float64')
        numeric = [c for c in df.columns if str(df[c].dtype) == 'Float64']
        if numeric:
            df['negative_numeric_flag'] = df[numeric].lt(0).fillna(False).any(axis=1).astype('boolean')
        tables[name] = df
    return tables


def main():
    tables = clean(pd.read_parquet(BRONZE))
    SILVER.mkdir(parents=True, exist_ok=True)
    print('\n--- Restoration Projection Silver Validation ---')
    for name, df in tables.items():
        path = SILVER / f'{name}.parquet'
        df.to_parquet(path, index=False, compression='snappy')
        saved = pd.read_parquet(path)
        pd.testing.assert_frame_equal(saved, df, check_column_type=False, check_names=False)
        print(f'{name}: {len(saved):,} records, {len(saved.columns)} columns — PASSED')
    print(f'\nTotal tables created: {len(tables)}')
    print(f'Total records: {sum(len(df) for df in tables.values()):,}')
    print('Validation: PASSED')


if __name__ == '__main__':
    main()
