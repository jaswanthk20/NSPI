
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

file_path = RAW_DIR / "Outage and ETR data 2016 - 2025.xlsx"

sheets = {
    "Outages 2016-2025": "bronze_outages",
    "Incident and ETR": "bronze_incident_etr"
}

for sheet_name, table_name in sheets.items():

    # Read source data without business transformations
    df = pd.read_excel(
        file_path,
        sheet_name=sheet_name,
        dtype="string",
        keep_default_na=False
    )

    # Add source lineage
    df["source_file"] = file_path.name
    df["source_sheet"] = sheet_name
    df["source_row"] = range(2, len(df) + 2)

    # Save as Parquet
    output_path = BRONZE_DIR / f"{table_name}.parquet"

    df.to_parquet(output_path, index=False)

    print(f"\nTable: {table_name}")
    print(f"Records: {len(df):,}")
    print(f"Columns: {len(df.columns)}")
    print(f"Saved to: {output_path}")
