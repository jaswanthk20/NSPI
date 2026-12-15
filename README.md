# NSPI — Data cleaning

Raw Excel workbooks are read directly into memory, cleaned and written to Parquet. The repository contains only the cleaning pipeline, not client datasets or generated documentation.

```
data/
  raw/       # original workbooks (local only)
  cleaned/   # cleaned Parquet tables (local only)
src/
  _read_inputs.py
  clean_all.py
  clean_*.py
  validate_cleaned.py
docs/        # generated quality reports and dictionary (local only)
```

## Run

Use Python 3.12 and install the pinned dependencies in requirements.txt. Place the 11 original workbooks in data/raw, using their original filenames. Run from the repository root:

```powershell
python -m pip install -r requirements.txt
python src/clean_all.py
```

For validation only: `python src/validate_cleaned.py`.

The expected output for the current workbook versions is 38 cleaned tables, 459,649 records and 671 columns. The existing three derived relationship tables (two bridges and feeder dimension) are excluded; feeder snapshots remain. Existing data quality flags and proposed storm date corrections are retained. Forecasts already supplied by the client are cleaned as source data, not recalculated. No EDA or forecasting evaluation is executed.

The validation checks fixed release counts, keys and source lineage, and regenerates docs/data_dictionary.csv and docs/validation_report.csv. Source definitions and flagged anomalies still require client verification. Raw workbooks are never rewritten.

## Migration

Before checking out this branch or merging it, back up existing local data and docs outside the repository: previous commits tracked those files. Restore the original workbooks to data/raw and rerun cleaning. Existing data/silver outputs and data/bronze intermediates are not required. Keep the old outputs in the backup until the new results have been verified. Existing commit history is not rewritten.
