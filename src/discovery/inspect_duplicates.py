
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file_path = RAW_DIR / "Outage and ETR data 2016 - 2025.xlsx"

outages = pd.read_excel(
    file_path,
    sheet_name="Outages 2016-2025"
)

etr = pd.read_excel(
    file_path,
    sheet_name="Incident and ETR"
)

datasets = [
    ("Outages", outages, "Index"),
    ("Incident and ETR", etr, "Incident")
]

for name, df, key in datasets:

    print(f"\n--- {name} ---")

    # Count redundant exact duplicate rows
    exact_duplicates = df.duplicated().sum()

    # Identify all rows sharing an incident ID
    repeated_ids = df[df[key].duplicated(keep=False)]

    # Check repeated IDs after removing exact duplicates
    distinct_records = df.drop_duplicates()

    counts = distinct_records[key].value_counts()

    print(f"Exact duplicate rows: {exact_duplicates:,}")
    print(f"Rows with repeated IDs: {len(repeated_ids):,}")
    print(f"IDs with multiple distinct records: {(counts > 1).sum():,}")


# Identify columns that vary within the same incident
for name, df, key in datasets:

    distinct_records = df.drop_duplicates()

    repeated_records = distinct_records[
        distinct_records[key].duplicated(keep=False)
    ]

    # Count distinct values per column for each incident
    variations = repeated_records.groupby(key).nunique(
        dropna=False
    )

    # Count incidents where each column varies
    varying_columns = (variations > 1).sum()

    print(f"\n--- Column Variations: {name} ---")
    print(varying_columns.sort_values(ascending=False))


# Inspect incidents affecting multiple feeders
feeder_counts = outages.groupby("Index")["Feeder"].nunique()

sample_ids = feeder_counts[feeder_counts > 1].head(3).index

columns = [
    "Index",
    "Territory",
    "Depot",
    "Source",
    "Feeder",
    "Feeder Sec",
    "CI",
    "CH",
    "Duration (Hrs)",
    "Begin Date & Time",
    "Restore Date & Time"
]

for incident_id in sample_ids:

    print(f"\n--- Incident: {incident_id} ---")

    print(
        outages.loc[
            outages["Index"] == incident_id, columns
        ].to_string(index=False)
    )

    print("\nCorresponding ETR records:")

    print(
        etr[etr["Incident"] == incident_id]
        .to_string(index=False)
    )
