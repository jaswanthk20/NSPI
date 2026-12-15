
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file = RAW_DIR / (
    "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
)

target_sheets = [
    "Cover Page",
    "ETR Summary",
    "ETR Strategy",
    "Drop Down Lists",
    "Dynamic Fields",
    "ETR Matrix",
    "Problem Code Priorities",
    "Priority Rules Read Me"
]

inventory = []

# ==================================================
# STEP 1: DISCOVER ETR STRATEGY WORKSHEETS
# ==================================================

with pd.ExcelFile(file) as workbook:

    print("\n--- Available Worksheets ---")

    for sheet in workbook.sheet_names:
        print(sheet)

    for sheet in target_sheets:

        df = pd.read_excel(
            workbook,
            sheet_name=sheet,
            header=None,
            dtype="string",
            keep_default_na=False
        )

        nonblank = (
            df.fillna("")
            .apply(lambda col: col.str.strip().ne(""))
        )

        inventory.append({
            "sheet": sheet,
            "rows": len(df),
            "columns": len(df.columns),
            "nonblank_rows": nonblank.any(axis=1).sum(),
            "nonblank_cells": nonblank.sum().sum()
        })

        print("\n" + "=" * 80)
        print(f"Worksheet: {sheet}")
        print(f"Rows: {len(df)}")
        print(f"Columns: {len(df.columns)}")

        # Preserve Excel row numbers
        display = df.copy()
        display.index = display.index + 1
        display.index.name = "Excel Row"

        print("\n--- First 20 Rows ---")
        print(display.head(20).to_string())

        print("\n--- Last 5 Rows ---")
        print(display.tail(5).to_string())

        print("\n--- Nonblank Values per Column ---")
        print(nonblank.sum().to_string())

# ==================================================
# STEP 2: SUMMARIZE WORKBOOK STRUCTURE
# ==================================================

inventory_df = pd.DataFrame(inventory)

print("\n--- ETR Strategy Workbook Inventory ---")
print(inventory_df.to_string(index=False))

assert len(inventory_df) == 8

print("\nDiscovery completed.")
print("Validation: PASSED")
