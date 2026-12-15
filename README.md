# NSPI — Data cleaning and relational schema

The cleaning pipeline processes nine original data workbooks into 26 Parquet tables. Two Scenario Planning Model workbooks are preserved unchanged in models/ and excluded from extraction.

```
data/
  raw/       # nine source workbooks, local only
  cleaned/   # 26 cleaned Parquet tables, local only
models/      # two original planning models, local only
src/         # extraction, cleaning, validation and optional catalog
docs/        # generated quality reports and dictionary, local only
```

## Run

Python 3.12; install pinned dependencies with `python -m pip install -r requirements.txt`.

Move only these two original Excel workbooks from data/raw into models/:
- 2026-007 Scenario Planning Model (Feb 23 Snow Wind) 2026.02.23 0400.xlsx
- Scenario Planning Model (2025.12.04 1400).xlsx

Back up the existing data/cleaned directory outside the project before rerunning. The previous 12 model-derived Parquet files must not remain in data/cleaned (the validator deliberately rejects unexpected Parquet files).

```powershell
python src/clean_all.py
python src/create_database.py
```

The second command is optional. It creates a local data/cleaned/nspi.duckdb catalog with views over the existing Parquet files (no duplicate data and no join assumptions). Rebuild the catalog after moving the project. The expected release is 26 tables, 458,565 records, 485 columns. The cleaning script generates docs/data_dictionary.csv and docs/validation_report.csv.

## Logical schema

| Schema | Tables |
|---|---|
| historical | `outages`, `incident_etr`, `storm_events` |
| network | `feeder_snapshots` |
| operational | `active_events`, `infoview_export` |
| etr_strategy | `etr_strategy_revisions`, `etr_profile_inputs`, `etr_matrix`, `problem_code_priorities`, `etr_dropdown_lists`, `etr_dynamic_fields`, `etr_business_rules` |
| restoration | `projection_setup`, `projection_crew_totals`, `events_by_etr_profile`, `restoration_projection_inputs`, `restoration_daily_projections`, `projection_reported_totals`, `projection_depot_allocations`, `projection_regional_allocations` |
| storm_scenarios | `storm_scenario_metadata`, `storm_scenario_weather`, `storm_scenario_regional_impact`, `storm_scenario_depot_impact`, `storm_scenario_reported_totals` |

### Grain and relationships

- historical.outages: one source outage record; key outage_record_id. historical.incident_etr: one source ETR record; key etr_record_id. incident_id is non-unique on both sides; do not directly join and sum measures without resolving the record grain. ETR issuance timestamps are unavailable.
- historical.storm_events: one source storm-list record; key storm_record_id. Proposed storm dates remain unverified; no outage-to-storm assignment is generated.
- network.feeder_snapshots: one source feeder record in a particular snapshot; key feeder_snapshot_id. Do not treat network_code alone as a unique historical feeder key.
- operational.active_events: one event record in a snapshot; key active_event_record_id. operational.infoview_export: one exported incident record; key infoview_record_id. Repeated incidents across snapshots are not duplicates.
- etr_strategy: seven different configuration, revision and rules tables. Each uses record_id as its validated key. Profile/band/revision fields must be resolved before combining them. Broken formulas remain flagged.
- restoration: eight tables covering setup, crew totals, profile events, projection inputs, daily projections, reported totals and allocations. Each has its own record_id; snapshots and row scope matter.
- storm_scenarios: five tables of supplied scenario estimates and weather, with separate regional/depot/total grains and record_id keys. They are client-reported estimates, not actual damage.

The proposed relational design is multi-grain, not a star or snowflake. Only existing record keys are validated; no new foreign keys or inferred relationships are imposed. No EDA, new forecasting, optimization or feature engineering is included. Source files are never rewritten.

## Privacy

Client files, generated data and model workbooks remain local. Git history is not rewritten; the repository should be private if past commits contain client materials.
