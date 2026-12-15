
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file = RAW_DIR / "RPP Storm List.xlsx"

workbook = pd.ExcelFile(file)

print("\n--- Storm Workbook Sheets ---")
print(workbook.sheet_names)

for sheet in workbook.sheet_names:

    df = pd.read_excel(
        file,
        sheet_name=sheet,
        header=None,
        dtype="string",
        keep_default_na=False
    )

    print(f"\n--- Sheet: {sheet} ---")
    print(f"Rows: {len(df):,}")
    print(f"Columns: {len(df.columns)}")

    print("\n--- First 10 Rows ---")
    print(df.head(10).to_string(index=False))
