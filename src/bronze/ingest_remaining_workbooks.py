
from pathlib import Path
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
BRONZE_DIR = ROOT_DIR / "data" / "bronze"
DOCS_DIR = ROOT_DIR / "docs"

# ==================================================
# 1. SOURCE CONFIGURATION
# ==================================================

sources = {
    "scenario_planning": [
        "2026-007 Scenario Planning Model (Feb 23 Snow Wind) 2026.02.23 0400.xlsx",
        "Scenario Planning Model (2025.12.04 1400).xlsx"
    ],
    "storm_scenarios": [
        "26-01-19 1046 2026-003 - Max Case WS Jan 19.xlsx",
        "26-01-19 1049 2026-003 - Half and Half WS Jan 19.xlsx",
        "26-01-19 1052 2026-003 - Half and Half WS (up one band) Jan 19.xlsx"
    ],
    "operational_projections": [
        "2026-003 Events by ETR 2026-01-18 0900.xlsx",
        "Events by ETR 2025.12.04 1600 All Events.xlsx",
        "Events by ETR 2025.12.04 1700 All Events.xlsx"
    ]
}

# Already processed in previous ingestion scripts
excluded_sheets = {
    "Active Event Data",
    "Feeder ETR Matrix"
}

records = []
inventory = []
layout = []

def serialize(value):
    return None if value is None else str(value)

# ==================================================
# 2. INGEST REMAINING WORKBOOKS
# ==================================================

for group, filenames in sources.items():

    for filename in filenames:

        file = RAW_DIR / filename

        assert file.exists(), f"Missing file: {file}"

        print(f"\nProcessing: {filename}")

        formulas = load_workbook(
            file,
            read_only=True,
            data_only=False
        )

        cached = load_workbook(
            file,
            read_only=True,
            data_only=True
        )

        try:

            for sheet in formulas.worksheets:

                sheet_name = sheet.title

                if (
                    group == "operational_projections"
                    and sheet_name in excluded_sheets
                ):
                    continue

                cached_sheet = cached[sheet_name]

                max_row = sheet.max_row or 1
                max_col = sheet.max_column or 1

                cell_count = 0
                formula_count = 0
                error_count = 0
                populated_rows = set()
                row_previews = []

                formula_rows = sheet.iter_rows(
                    max_row=max_row,
                    max_col=max_col
                )

                cached_rows = cached_sheet.iter_rows(
                    max_row=max_row,
                    max_col=max_col
                )

                for row_number, (frow, crow) in enumerate(
                    zip(formula_rows, cached_rows),
                    start=1
                ):

                    preview = []

                    for col_number, (fcell, ccell) in enumerate(
                        zip(frow, crow),
                        start=1
                    ):

                        if (
                            fcell.value is None
                            and ccell.value is None
                        ):
                            continue

                        letter = get_column_letter(col_number)

                        is_formula = fcell.data_type == "f"
                        is_error = ccell.data_type == "e"

                        original = getattr(
                            fcell.value,
                            "text",
                            fcell.value
                        )

                        records.append({
                            "workbook_group": group,
                            "source_file": filename,
                            "source_sheet": sheet_name,
                            "source_row": row_number,
                            "source_column": col_number,
                            "source_column_letter": letter,
                            "cell_coordinate": (
                                letter + str(row_number)
                            ),
                            "original_value": serialize(original),
                            "cached_value": serialize(ccell.value),
                            "original_data_type": fcell.data_type,
                            "cached_data_type": ccell.data_type,
                            "formula_text": (
                                serialize(original)
                                if is_formula else None
                            ),
                            "is_formula_flag": is_formula,
                            "cached_error_flag": is_error,
                            "missing_cache_flag": (
                                is_formula
                                and ccell.value is None
                            )
                        })

                        cell_count += 1
                        formula_count += int(is_formula)
                        error_count += int(is_error)

                        populated_rows.add(row_number)

                        if len(preview) < 15:
                            value = (
                                ccell.value
                                if ccell.value is not None
                                else original
                            )

                            preview.append(
                                f"{letter}: {value}"
                            )

                    if preview:
                        row_previews.append(
                            f"Row {row_number}: "
                            + " | ".join(preview)
                        )

                inventory.append({
                    "workbook_group": group,
                    "source_file": filename,
                    "source_sheet": sheet_name,
                    "source_rows": max_row,
                    "source_columns": max_col,
                    "populated_rows": len(populated_rows),
                    "populated_cells": cell_count,
                    "formulas": formula_count,
                    "cached_errors": error_count
                })

                layout.extend([
                    "",
                    "=" * 80,
                    f"Workbook: {filename}",
                    f"Worksheet: {sheet_name}",
                    f"Dimensions: {max_row} x {max_col}"
                ])

                layout.extend(row_previews[:15])

                if len(row_previews) > 15:
                    layout.append("...")
                    layout.extend(row_previews[-5:])

                print(
                    f"  {sheet_name}: "
                    f"{cell_count:,} populated cells"
                )

        finally:
            formulas.close()
            cached.close()

# ==================================================
# 3. STANDARDIZE DATA TYPES
# ==================================================

bronze = pd.DataFrame(records)

for column in bronze.columns:

    if column in ["source_row", "source_column"]:

        bronze[column] = bronze[column].astype("Int64")

    elif column.endswith("_flag"):

        bronze[column] = bronze[column].astype("boolean")

    else:

        bronze[column] = bronze[column].astype("string")

# ==================================================
# 4. VALIDATE
# ==================================================

assert bronze["source_file"].nunique() == 8
assert bronze["workbook_group"].nunique() == 3

assert not bronze.duplicated([
    "source_file",
    "source_sheet",
    "cell_coordinate"
]).any()

assert bronze["source_row"].gt(0).all()
assert bronze["source_column"].gt(0).all()

inventory_df = pd.DataFrame(inventory)

assert len(bronze) == inventory_df["populated_cells"].sum()

# ==================================================
# 5. SAVE BRONZE AND CLEANING REFERENCES
# ==================================================

output = BRONZE_DIR / "bronze_remaining_workbook_cells.parquet"

bronze.to_parquet(
    output,
    index=False,
    compression="snappy"
)

saved = pd.read_parquet(output)

pd.testing.assert_frame_equal(saved, bronze)

inventory_df.to_csv(
    DOCS_DIR / "remaining_workbook_inventory.csv",
    index=False
)

(DOCS_DIR / "remaining_workbook_layout.txt").write_text(
    "\n".join(layout),
    encoding="utf-8"
)

# ==================================================
# 6. FINAL SUMMARY
# ==================================================

print("\n--- Remaining Bronze Ingestion Summary ---")

print(
    inventory_df.groupby("workbook_group").agg(
        workbooks=("source_file", "nunique"),
        worksheets=("source_sheet", "size"),
        populated_cells=("populated_cells", "sum"),
        formulas=("formulas", "sum"),
        cached_errors=("cached_errors", "sum")
    ).to_string()
)

print("\n--- Final Validation ---")
print(f"Workbooks: {saved['source_file'].nunique()}")
print(f"Worksheets: {len(inventory_df)}")
print(f"Total cell records: {len(saved):,}")
print(f"Total columns: {len(saved.columns)}")
print(f"Saved to: {output}")
print("Validation: PASSED")
