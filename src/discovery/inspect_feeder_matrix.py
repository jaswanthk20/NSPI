
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

# Discover feeder matrix worksheets
inventory = []

for file in sorted(RAW_DIR.glob("*.xlsx")):

    if file.name.startswith("~$"):
        continue

    with pd.ExcelFile(file) as workbook:

        for sheet in workbook.sheet_names:

            sheet_name = sheet.strip().lower()

            if "feeder" not in sheet_name:
                continue

            if "matrix" not in sheet_name:
                continue

            df = pd.read_excel(
                workbook,
                sheet_name=sheet,
                header=None,
                dtype="string",
                keep_default_na=False
            )

            inventory.append({
                "workbook": file.name,
                "sheet": sheet,
                "rows": len(df),
                "columns": len(df.columns)
            })

            print("\n" + "=" * 70)
            print(f"Workbook: {file.name}")
            print(f"Sheet: {sheet}")
            print(f"Rows: {len(df):,}")
            print(f"Columns: {len(df.columns)}")

            print("\n--- First 10 Rows ---")
            print(df.head(10).to_string(index=False))

# Summarize discovery
inventory_df = pd.DataFrame(inventory)

print("\n--- Feeder Matrix Inventory ---")
print(inventory_df.to_string(index=False))

print(f"\nTotal feeder matrix worksheets: {len(inventory_df)}")
