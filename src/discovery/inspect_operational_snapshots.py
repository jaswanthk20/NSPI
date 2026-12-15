
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

target_sheets = [
    "Active Event Data",
    "Infoview Export"
]

inventory = []

# ==================================================
# DISCOVER OPERATIONAL SNAPSHOTS
# ==================================================

for file in sorted(RAW_DIR.glob("*.xlsx")):

    if file.name.startswith("~$"):
        continue

    with pd.ExcelFile(file) as workbook:

        for sheet in workbook.sheet_names:

            if sheet.strip() not in target_sheets:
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

            print("\n" + "=" * 80)
            print(f"Workbook: {file.name}")
            print(f"Sheet: {sheet}")
            print(f"Rows: {len(df):,}")
            print(f"Columns: {len(df.columns)}")

            print("\n--- First 8 Rows ---")
            print(df.head(8).to_string(index=False))

            print("\n--- Last 3 Rows ---")
            print(df.tail(3).to_string(index=False))

            print("\n--- Nonblank Values per Column ---")

            nonblank = (
                df.fillna("")
                .apply(lambda col: col.str.strip().ne(""))
                .sum()
            )

            print(nonblank.to_string())

# ==================================================
# SUMMARIZE INVENTORY
# ==================================================

inventory_df = pd.DataFrame(inventory)

print("\n--- Operational Snapshot Inventory ---")
print(inventory_df.to_string(index=False))

print(f"\nTotal operational worksheets: {len(inventory_df)}")

print("\nDiscovery completed.")
