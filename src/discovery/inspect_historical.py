
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file_path = RAW_DIR / "Outage and ETR data 2016 - 2025.xlsx"

sheets = ["Outages 2016-2025", "Incident and ETR"]

for sheet in sheets:

    df = pd.read_excel(
        file_path,
        sheet_name=sheet,
        nrows=5
    )

    print(f"\nSheet: {sheet}")

    print("\nColumn Names:")
    for column in df.columns:
        print(f"  - {column}")

    print("\nSample Records:")
    print(df.to_string(index=False))
