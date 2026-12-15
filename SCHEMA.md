# NSPI data schema

The Parquet files retain their original cleaned grain. DuckDB views provide logical namespaces, not a new data layer. No unverified joins are created.

| Schema | Tables |
|---|---|
| historical | `outages`, `incident_etr`, `storm_events` |
| network | `feeder_snapshots` |
| operational | `active_events`, `infoview_export` |
| etr_strategy | `etr_strategy_revisions`, `etr_profile_inputs`, `etr_matrix`, `problem_code_priorities`, `etr_dropdown_lists`, `etr_dynamic_fields`, `etr_business_rules` |
| restoration | `projection_setup`, `projection_crew_totals`, `events_by_etr_profile`, `restoration_projection_inputs`, `restoration_daily_projections`, `projection_reported_totals`, `projection_depot_allocations`, `projection_regional_allocations` |
| storm_scenarios | `storm_scenario_metadata`, `storm_scenario_weather`, `storm_scenario_regional_impact`, `storm_scenario_depot_impact`, `storm_scenario_reported_totals` |

## Keys and grain

- `historical.outages`: one source outage record; PK `outage_record_id`.
- `historical.incident_etr`: one source ETR record; PK `etr_record_id`. Both historical tables can repeat `incident_id`; do not enforce a one-to-one join.
- `historical.storm_events`: one source storm-list record; PK `storm_record_id`. Proposed dates remain unverified.
- `network.feeder_snapshots`: one source feeder record within a snapshot; PK `feeder_snapshot_id`.
- `operational.active_events`: one active event record within a snapshot; PK `active_event_record_id`.
- `operational.infoview_export`: one exported incident record; PK `infoview_record_id`.
- Strategy, restoration and storm scenario tables retain individual `record_id` keys. Their revision, profile, snapshot, region, depot and total scopes differ by table.

No new foreign keys, bridges or model calculations are asserted. Client-provided estimates remain estimates; no actual restoration outcomes are inferred.

## Local use

Run `python src/validate_cleaned.py` and `python src/create_database.py`.
Run `python src/clean_all.py` only when the source data needs to be reprocessed.
The optional database contains views over absolute Parquet paths; recreate it if the project moves.
