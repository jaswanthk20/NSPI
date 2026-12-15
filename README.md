# NSPI — Data cleaning

Nine original data workbooks are cleaned into 26 Parquet tables. The two Scenario Planning Model workbooks remain unchanged in `models/`, excluded from cleaning. Raw workbooks and generated data stay local.

```
data/
  raw/
  cleaned/
models/
src/
docs/
```

Run from the project root using Python 3.12 and the pinned requirements:

```powershell
python src/clean_all.py
python src/create_database.py
```

The optional DuckDB catalog (`data/cleaned/nspi.duckdb`) contains 26 views in six logical schemas over existing Parquet files. No data is duplicated. Rebuild it after moving the project. Run `python src/validate_cleaned.py` for validation alone.

Expected release: 26 cleaned tables, 458,565 records and 485 columns. The existing quality flags, source lineage and proposed storm date corrections are retained. No new relationships, EDA or forecasting are generated. The schema design is in `SCHEMA.md`.

Client data and models are ignored by Git. Earlier commit history is not rewritten by this project.
