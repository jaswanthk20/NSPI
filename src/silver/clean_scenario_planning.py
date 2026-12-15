from pathlib import Path
from collections import defaultdict
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SILVER = ROOT / 'data' / 'silver'
bronze = pd.read_parquet(ROOT / 'data' / 'bronze' / 'bronze_remaining_workbook_cells.parquet')
bronze = bronze.loc[bronze['workbook_group'].eq('scenario_planning')].copy()
assert bronze['source_file'].nunique() == 2
assert not bronze.duplicated(['source_file', 'source_sheet', 'cell_coordinate']).any()

records = defaultdict(list)


def text(value):
    if pd.isna(value):
        return None
    return ' '.join(str(value).split()) or None


def number(value):
    value = text(value)
    if value is None:
        return None
    return float(value)


def date(value):
    value = text(value)
    if value is None:
        return pd.NaT
    # Handle both Excel serial dates and serialized datetime values.
    try:
        serial = float(value)
    except ValueError:
        return pd.to_datetime(value, errors='raise')
    return pd.to_datetime(serial, unit='D', origin='1899-12-30').round('ms')


for filename, workbook in bronze.groupby('source_file', sort=True):
    sheets = {
        sheet: dict(zip(group['cell_coordinate'], group['cached_value']))
        for sheet, group in workbook.groupby('source_sheet')
    }

    def get(sheet, row, col):
        return text(sheets[sheet].get(f'{col}{row}'))

    def emit(table, sheet, row, data, suffix=''):
        records[table].append({
            'record_id': f'{filename}|{sheet}|{row}|{suffix}',
            'source_file': filename,
            'source_sheet': sheet,
            'source_row': row,
            **data
        })

    def fields(sheet, row, mapping, convert=number):
        return {name: convert(get(sheet, row, col)) for col, name in mapping.items()}

    # 1. Workbook metadata and model inputs.
    sheet = 'Summary'
    storm_date = date(get(sheet, 8, 'I'))
    emit('silver_scenario_plan_metadata', sheet, 8, {
        'model_version': get(sheet, 3, 'H'),
        'storm_date': storm_date,
        'plan_datetime': date(get(sheet, 10, 'I')),
        'forecast_datetime': date(get(sheet, 12, 'I')),
        'responsible': get(sheet, 14, 'I'),
    })
    for s in range(1, 5):
        emit('silver_scenario_parameters', 'Regional Crew Allocation', 17+s, {
            'scenario_number': s,
            'restoration_difficulty_factor': number(get('Regional Scenarios', 6, 'F')),
            'crew_hours_per_event': number(get('Regional Crew Allocation', 17, 'D')),
            'estimated_hours_per_day': number(get('Regional Crew Allocation', 18, 'D')),
            'day_format': get('Regional Crew Allocation', 19, 'D'),
            'restore_95_duration_fraction': number(get('Regional Crew Allocation', 17+s, 'I')),
        })

    # 2. Regional scenarios and crew allocations. Keep totals identifiable.
    for s in range(1, 5):
        sheet = 'Regional Scenarios'
        header = 8 + 9*(s-1)
        assert get(sheet, header, 'B') == f'Scenario {s}'
        for r in range(header+2, header+7):
            region = get(sheet, r, 'B')
            assert region is not None
            d = fields(sheet, r, dict(zip('FGHI', ['first_customer_off', 'restoration_start', 'restore_95_datetime', 'restore_100_datetime'])), date)
            d.update(fields(sheet, r, dict(zip('CDEJKL', ['crews', 'customer_impact', 'person_hours', 'event_duration_days', 'minimum_dx_crews', 'customers_per_day']))))
            timeline = [d[x] for x in ['first_customer_off', 'restoration_start', 'restore_95_datetime', 'restore_100_datetime']]
            d['timeline_inconsistent_flag'] = None if any(pd.isna(x) for x in timeline) else any(a > b for a,b in zip(timeline, timeline[1:]))
            emit('silver_regional_scenarios', sheet, r, {'scenario_number': s, 'region': region, 'row_scope': 'total' if region.endswith('Total') else 'region', **d})

        sheet = 'Regional Crew Allocation'
        cols = 'CDEFGHIJKLMNOPQR'[4*(s-1):4*s]
        for r in range(11, 16):
            region = get(sheet, r, 'B')
            assert region is not None
            emit('silver_regional_crew_allocation', sheet, r, {
                'scenario_number': s, 'region': region,
                'row_scope': 'total' if region == 'Provincial' else 'region',
                'source_column_letter': cols[0],
                **fields(sheet, r, dict(zip(cols, ['crew_days', 'events', 'crews', 'days_of_restoration'])))
            }, str(s))

    # The February workbook includes additional ideal/secured crew inputs.
    sheet = 'Regional Crew Allocation'
    for r in list(range(29, 34)) + list(range(36, 41)):
        territory = get(sheet, r, 'D')
        if territory is None:
            continue
        emit('silver_regional_crew_capacity', sheet, r, {
            'territory_raw': territory,
            'capacity_type': 'ideal' if r <= 33 else 'secured',
            'row_scope': 'total' if territory.rstrip(':') == 'Total' else 'region',
            **fields(sheet, r, dict(zip('EFGHIJ', ['external_buckets', 'external_diggers', 'internal_day', 'internal_night', 'internal_total', 'internal_external_total'])))
        })

    # 3. Depot breakdown and allocation, including explicit subtotal rows.
    depot_metrics = dict(zip('DEFGHIJKL', ['customers_out', 'line_crew_person_hours', 'tree_crew_person_hours', 'transmission_crew_person_hours', 'feeders_off', 'plt_crew_hours', 'tree_crew_hours', 'tx_crew_hours', 'total_crew_hours']))
    allocation_metrics = dict(zip('NOPQRSUVW', ['nspi_day_crews', 'nspi_night_crews', 'external_crews', 'total_crews', 'plt_restoration_hours_per_crew', 'rounded_external_crews', 'tree_crews', 'tree_restoration_hours_per_crew', 'rounded_tree_crews']))
    for s in range(1, 5):
        base = 9 + 41*(s-1)
        for sheet, table in [('Depot Breakdown', 'silver_depot_breakdown'), ('Depot Allocation', 'silver_depot_allocation')]:
            assert get(sheet, base, 'C') == 'Depot'
            for r in list(range(base+1, base+32)) + list(range(base+33, base+37)):
                b, c = get(sheet, r, 'B'), get(sheet, r, 'C')
                scope = 'depot' if b and c else ('total' if b == 'Total' else 'region_total')
                assert b or c
                data = fields(sheet, r, depot_metrics)
                if sheet == 'Depot Allocation':
                    data.update(fields(sheet, r, allocation_metrics))
                emit(table, sheet, r, {'scenario_number': s, 'row_scope': scope, 'region': b if scope != 'region_total' else c, 'depot': c if scope == 'depot' else None, **data})
            if sheet == 'Depot Allocation':
                r = base+37
                emit('silver_depot_external_crew_inputs', sheet, r, {
                    'scenario_number': s,
                    'plt_external_value': number(get(sheet, r, 'P')),
                    'plt_adjacent_value_unverified': get(sheet, r, 'Q'),
                    'tree_external_value': number(get(sheet, r, 'V')),
                    'tree_adjacent_value_unverified': get(sheet, r, 'W'),
                })

    # 4. Scenario weather inputs and damage predictions (not actuals).
    damage = dict(zip('BCDEFGHIJKLM', ['customers_out', 'plt_person_hours', 'vegetation_person_hours', 'transmission_person_hours', 'feeders_off', 'branch_lines_off', 'services', 'conductor_spans', 'transformers', 'poles', 'trees_on_spans', 'transmission_structures']))
    weather = dict(zip('ABCDEFGHJK', ['weather_region', 'wind_speed_kmh_band', 'wind_direction', 'wind_duration_band', 'weather_type_1', 'severity_1', 'weather_type_2', 'severity_2', 'ground_condition_raw', 'foliage_season_raw']))
    for s in range(1, 5):
        sheet = f'Scenario {s}'
        label = get(sheet, 4, 'I')
        model_datetime = date(get(sheet, 1, 'M'))
        assert get(sheet, 6, 'A') == 'Region'
        for r in range(7, 15):
            emit('silver_scenario_weather', sheet, r, {
                'scenario_number': s, 'scenario_label': label, 'model_datetime': model_datetime,
                **fields(sheet, r, weather, text)
            })
        for r in list(range(19, 24)) + list(range(28, 58)):
            area = get(sheet, r, 'A')
            assert area is not None
            emit('silver_scenario_damage_predictions', sheet, r, {
                'scenario_number': s, 'scenario_label': label, 'model_datetime': model_datetime,
                'area_code': area,
                'area_scope': 'depot' if r >= 28 else ('total' if r == 23 else 'region'),
                **fields(sheet, r, damage)
            })

    # 5. Restoration targets. Original dates may be stale template dates.
    sheet = 'Restoration Target'
    target_start = date(get(sheet, 8, 'D'))
    for s, r in enumerate([17, 29, 42, 54], 1):
        assert get(sheet, r, 'B') == 'Date of Restoration'
        for col in 'DEFGHIJK':
            target = date(get(sheet, r, col))
            emit('silver_scenario_restoration_targets', sheet, r, {
                'scenario_number': s, 'source_column_letter': col,
                'target_start_datetime': target_start, 'target_datetime': target,
                'target_weekday_raw': get(sheet, r+1, col),
                'plt_hours': number(get(sheet, r-4, 'C')),
                'customers_impacted': number(get(sheet, r-3, 'C')),
                'productive_hours_per_day': number(get(sheet, r-2, 'C')),
                'restore_95_factor': number(get(sheet, r-1, 'C')),
                'crews_required_95': number(get(sheet, r+2, col)),
                'crews_required_100': number(get(sheet, r+3, col)),
                'days_95': number(get(sheet, r+4, col)),
                'target_before_storm_flag': None if pd.isna(target) or pd.isna(storm_date) else target < storm_date,
            }, col)

    # 6. Application version history (not storm revisions).
    sheet = 'Change Log'
    for r in range(5, 9):
        emit('silver_scenario_model_change_log', sheet, r, {
            'change_date': date(get(sheet, r, 'B')),
            'author': get(sheet, r, 'C'),
            'change_description': get(sheet, r, 'D'),
            'version_raw': get(sheet, r, 'E'),
        })

# 7. Validate and save. No imputation, rounding of estimates, or formula repair.
expected = {
    'silver_scenario_plan_metadata': 2,
    'silver_scenario_parameters': 8,
    'silver_regional_scenarios': 40,
    'silver_regional_crew_allocation': 40,
    'silver_regional_crew_capacity': 10,
    'silver_depot_breakdown': 280,
    'silver_depot_allocation': 280,
    'silver_depot_external_crew_inputs': 8,
    'silver_scenario_weather': 64,
    'silver_scenario_damage_predictions': 280,
    'silver_scenario_restoration_targets': 64,
    'silver_scenario_model_change_log': 8,
}
assert set(records) == set(expected)
tables = {}
for name, rows in records.items():
    df = pd.DataFrame(rows)
    assert len(df) == expected[name], (name, len(df), expected[name])
    assert df['record_id'].is_unique
    assert df['source_row'].gt(0).all()
    df['source_row'] = df['source_row'].astype('Int64')
    if 'scenario_number' in df:
        df['scenario_number'] = df['scenario_number'].astype('Int64')
    for col in df.columns:
        if col.endswith('_flag'):
            df[col] = df[col].astype('boolean')
        elif pd.api.types.is_datetime64_any_dtype(df[col]):
            continue
        elif pd.api.types.is_float_dtype(df[col]):
            df[col] = df[col].astype('Float64')
        elif col not in ['source_row', 'scenario_number']:
            # Some numeric columns can be entirely null; keep a numeric schema.
            numeric_names = set(depot_metrics.values()) | set(allocation_metrics.values()) | set(damage.values()) | {'external_buckets','external_diggers','internal_day','internal_night','internal_total','internal_external_total'}
            df[col] = df[col].astype('Float64' if col in numeric_names else 'string')
    numeric_cols = [c for c in df.select_dtypes(include='number').columns if c not in ['source_row', 'scenario_number']]
    if numeric_cols:
        df['negative_numeric_flag'] = df[numeric_cols].lt(0).fillna(False).any(axis=1).astype('boolean')
    tables[name] = df

SILVER.mkdir(parents=True, exist_ok=True)
print('\n--- Scenario Planning Silver Validation ---')
for name, df in tables.items():
    path = SILVER / f'{name}.parquet'
    df.to_parquet(path, index=False, compression='snappy')
    saved = pd.read_parquet(path)
    pd.testing.assert_frame_equal(saved, df, check_column_type=False)
    print(f'{name}: {len(saved):,} records, {len(saved.columns)} columns — PASSED')
print(f'\nTotal tables created: {len(tables)}')
print(f'Total records: {sum(map(len, tables.values())):,}')
print('Validation: PASSED')
