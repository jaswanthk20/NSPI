# NSPI — Modernizing ETR Forecasting

Data preparation for the Nova Scotia Power (NSPI) Estimated Time of Restoration (ETR) forecasting capstone project at Dalhousie University.

The current scope is **data cleaning, source traceability, structural validation and database organization**. The pipeline converts source Excel data into typed Parquet datasets and exposes them through a local DuckDB database catalog. Forecasting, exploratory analysis and optimization are outside the scope of this release.

## Project status

| Metric | Validated result |
|---|---:|
| Source data workbooks | 9 |
| Original planning models retained separately | 2 |
| Cleaned Parquet tables | 26 |
| Logical database schemas | 6 |
| Total records across tables | 458,565 |
| Total columns across tables | 485 |
| Structural validation | 26/26 passed |
| DuckDB view validation | 26/26 passed |

The counts represent the current validated source workbook versions. Records are summed across tables of different grains; they are not a count of unique outage incidents.

## Repository structure

```text
NSPI/
├── data/
│   ├── raw/                          # Original data workbooks (local)
│   └── cleaned/                      # 26 cleaned Parquet files (local)
│       └── nspi.duckdb               # Database catalog (local)
├── models/                           # Original planning models (local)
├── src/
│   ├── _read_inputs.py               # Source extraction helpers
│   ├── clean_all.py                  # Complete cleaning pipeline
│   ├── clean_active_events.py
│   ├── clean_etr_strategy.py
│   ├── clean_feeder_snapshots.py
│   ├── clean_incident_etr.py
│   ├── clean_infoview_export.py
│   ├── clean_outages.py
│   ├── clean_restoration_projections.py
│   ├── clean_storm_events.py
│   ├── clean_storm_scenarios.py
│   ├── create_database.py            # DuckDB schemas and views
│   └── validate_cleaned.py           # Structural validation and dictionary
├── docs/                             # Generated quality reports (local)
├── assets/                           # README diagrams
├── SCHEMA.md                         # Schema documentation
├── README.md
├── requirements.txt
└── .gitignore
```

There is no persistent Bronze, Silver or Gold layer. Source extraction occurs in memory; only cleaned datasets are written to `data/cleaned/`. Original Excel workbooks are not rewritten.

## Database schema

NSPI uses a **subject-oriented relational design** with six logical DuckDB schemas. The database provides views over the 26 existing Parquet files rather than storing a second copy of the records. Each table retains its original grain and source lineage.

![NSPI database schema and conceptual relationships](assets/database-schema-diagram.png)

> **Diagram interpretation:** The illustration above is a conceptual relationship diagram, not executable DDL or an exact physical ERD. Some illustrated column names and PK labels are shorthand that differ from the implemented schema. In particular, the strategy, restoration and storm scenario tables use `record_id` as their validated record key. The legacy ETR matrix contains broken references; it is not a verified source of final assignments. Arrows indicate possible business relationships, not enforced foreign keys or verified joins. Use `docs/data_dictionary.csv` and the implemented views for actual column names and types.

### Schema inventory

| Schema | Tables | Records | Subject area |
|---|---:|---:|---|
| `historical` | 3 | 454,664 | Historical outages, ETRs and storm timelines |
| `network` | 1 | 1,822 | Feeder classification snapshots |
| `operational` | 2 | 648 | Active events and Infoview observations |
| `etr_strategy` | 7 | 625 | ETR configurations, revisions and rules |
| `restoration` | 8 | 674 | Reported crew allocations and restoration projections |
| `storm_scenarios` | 5 | 132 | Client-supplied storm scenario estimates |
| **Total** | **26** | **458,565** | |

### Table catalog and source lineage

The following diagram documents the purpose, row count and source workbook/worksheet for each table.

![NSPI database table catalog and source lineage](assets/database-data-lineage.png)

<details>
<summary><strong>View all 26 database views and validated record keys</strong></summary>

| Schema | View | Rows | Validated record key |
|---|---|---:|---|
| historical | `outages` | 155,545 | `outage_record_id` |
| historical | `incident_etr` | 298,919 | `etr_record_id` |
| historical | `storm_events` | 200 | `storm_record_id` |
| network | `feeder_snapshots` | 1,822 | `feeder_snapshot_id` |
| operational | `active_events` | 603 | `active_event_record_id` |
| operational | `infoview_export` | 45 | `infoview_record_id` |
| etr_strategy | `etr_strategy_revisions` | 385 | `record_id` |
| etr_strategy | `etr_profile_inputs` | 77 | `record_id` |
| etr_strategy | `etr_matrix` | 54 | `record_id` |
| etr_strategy | `problem_code_priorities` | 29 | `record_id` |
| etr_strategy | `etr_dropdown_lists` | 35 | `record_id` |
| etr_strategy | `etr_dynamic_fields` | 35 | `record_id` |
| etr_strategy | `etr_business_rules` | 10 | `record_id` |
| restoration | `projection_setup` | 3 | `record_id` |
| restoration | `projection_crew_totals` | 45 | `record_id` |
| restoration | `events_by_etr_profile` | 210 | `record_id` |
| restoration | `restoration_projection_inputs` | 84 | `record_id` |
| restoration | `restoration_daily_projections` | 252 | `record_id` |
| restoration | `projection_reported_totals` | 4 | `record_id` |
| restoration | `projection_depot_allocations` | 66 | `record_id` |
| restoration | `projection_regional_allocations` | 10 | `record_id` |
| storm_scenarios | `storm_scenario_metadata` | 3 | `record_id` |
| storm_scenarios | `storm_scenario_weather` | 24 | `record_id` |
| storm_scenarios | `storm_scenario_regional_impact` | 12 | `record_id` |
| storm_scenarios | `storm_scenario_depot_impact` | 90 | `record_id` |
| storm_scenarios | `storm_scenario_reported_totals` | 3 | `record_id` |

These keys are checked for uniqueness and non-null values during validation. They are not SQL primary-key constraints on DuckDB views.

</details>

## Input workbooks

Place the following nine data workbooks in `data/raw/`, preserving their original filenames:

| Source workbook | Data category |
|---|---|
| `Outage and ETR data 2016 - 2025.xlsx` | Historical outages and ETR records |
| `RPP Storm List.xlsx` | Historical storm events |
| `ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx` | Strategy, feeder matrix and Infoview |
| `2026-003 Events by ETR 2026-01-18 0900.xlsx` | Operational and restoration reports |
| `Events by ETR 2025.12.04 1600 All Events.xlsx` | Operational and restoration reports |
| `Events by ETR 2025.12.04 1700 All Events.xlsx` | Operational and restoration reports |
| `26-01-19 1046 2026-003 - Max Case WS Jan 19.xlsx` | Storm scenario report |
| `26-01-19 1049 2026-003 - Half and Half WS Jan 19.xlsx` | Storm scenario report |
| `26-01-19 1052 2026-003 - Half and Half WS (up one band) Jan 19.xlsx` | Storm scenario report |

### Planning models (excluded from cleaning)

The following two existing operational models are retained unchanged in `models/` and are not required to execute the data cleaning pipeline:

- `2026-007 Scenario Planning Model (Feb 23 Snow Wind) 2026.02.23 0400.xlsx`
- `Scenario Planning Model (2025.12.04 1400).xlsx`

Other client-supplied projection and scenario **reports** remain in the dataset. Their estimates are preserved as reported, not treated as actual outcomes or newly generated forecasts.

## Getting started

### 1. Set up the environment

Use Python 3.12 and run the following commands from the project root in Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If an existing virtual environment is already active, skip its creation and activation. Copy the authorized input workbooks into `data/raw/` before running the pipeline.

### 2. Clean and validate the data

```powershell
python src/clean_all.py
```

The runner executes the nine dataset cleaning scripts followed by structural validation. It standardizes column names and types, handles missing values, preserves source lineage and flags unresolved data quality issues. Existing cleaned outputs should be backed up before regeneration. The validator expects the 26-table release; obsolete Parquet files from earlier versions must be archived outside `data/cleaned/`.

If the cleaned datasets already exist, validate without repeating extraction:

```powershell
python src/validate_cleaned.py
```

### 3. Create the database catalog

```powershell
python src/create_database.py
```

This validates the cleaned tables and creates `data/cleaned/nspi.duckdb`, containing 26 views across six schemas. The catalog uses local file paths to access Parquet data; recreate it after relocating the project or transferring it to another computer.

### 4. Inspect the database

```powershell
python -c "import duckdb; con = duckdb.connect('data/cleaned/nspi.duckdb', read_only=True); print(con.sql('SHOW ALL TABLES'))"
```

Example SQL queries for inspecting the schema and a source table:

```sql
DESCRIBE historical.outages;
SELECT * FROM historical.incident_etr LIMIT 10;
```

## Data quality and validation

The cleaning pipeline retains the original source workbook, worksheet and row identifiers where applicable. It validates expected row and column counts, record key uniqueness, missing key values, and source lineage. Data quality flags preserve uncertainty rather than silently replacing questionable source values.

Generated documentation in `docs/` includes:

| File | Purpose |
|---|---|
| `data_dictionary.csv` | Column names, data types, missing-value counts and distinct-value counts |
| `validation_report.csv` | Table-level structural validation results |
| `storm_start_date_review.csv` | Proposed storm start-date review |
| `storm_datetime_review.csv` | Proposed storm timeline review |
| `storm_verification_register.csv` | Storm records and issues requiring confirmation |

### Known source limitations

- `incident_id` is not unique in either historical table. Direct joins can multiply records and must not be assumed to be one-to-one.
- Historical ETR issuance timestamps are unavailable; recorded ETR values alone do not establish the timing of each revision.
- Some storm dates are ambiguous. Proposed corrections remain unverified.
- Historical duration and timestamp inconsistencies, missing fields and exact duplicate records are flagged rather than arbitrarily discarded.
- Some workbook formulas contain broken references or missing cached values. These are not repaired or recalculated.
- Operational snapshot dates and reported model outputs may not represent verified restoration outcomes.

Successful structural validation does not establish the correctness of every source value or business relationship. No inferred bridges, new forecasts or unverified foreign-key constraints are generated in this release.

## Data confidentiality

Client workbooks, original planning models, cleaned datasets, the DuckDB catalog, virtual environments and generated data-quality reports are intended to remain local and are excluded from Git tracking by `.gitignore`. The diagrams in `assets/` contain schema metadata, not incident-level source records. Only publish them if authorized by the project and client.

Removing a file from the current Git tree does not remove it from existing Git history. Check repository visibility and historical commits before sharing the repository externally.

---

**Current release:** data cleaning and database organization complete; 26/26 tables and 26/26 database views validated locally. Further business verification, forecasting and optimization are separate project activities.
