
from pathlib import Path
from openpyxl import load_workbook
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
DOCS_DIR = ROOT_DIR / "docs"

excel_files = sorted(
    file for file in RAW_DIR.glob("*.xlsx")
    if not file.name.startswith("~$")
)

inventory = []

for file in excel_files:

    workbook = load_workbook(file, read_only=True)

    try:
        for sheet in workbook.worksheets:

            inventory.append({
                "file_name": file.name,
                "sheet_name": sheet.title,
                "worksheet_rows": sheet.max_row,
                "worksheet_columns": sheet.max_column
            })
    finally:
        workbook.close()

df = pd.DataFrame(inventory)

output_path = DOCS_DIR / "dataset_inventory.csv"

df.to_csv(output_path, index=False)

print(f"Total workbooks: {len(excel_files)}")
print(f"Total worksheets: {len(df)}")
print(f"Inventory saved to: {output_path}")
