
from pathlib import Path
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

filename = "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
file = RAW_DIR / filename

# ==================================================
# STEP 1: DEFINE WORKSHEET DIMENSIONS
# ==================================================

sheet_dimensions = {
    "Cover Page": (22, 6),
    "ETR Summary": (83, 18),
    "ETR Strategy": (108, 4),
    "Drop Down Lists": (26, 3),
    "Dynamic Fields": (36, 2),
    "ETR Matrix": (55, 12),
    "Problem Code Priorities": (31, 5),
    "Priority Rules Read Me": (15, 1)
}

# ==================================================
# STEP 2: LOAD FORMULAS AND CACHED VALUES
# ==================================================

formula_workbook = load_workbook(
    file,
    read_only=True,
    data_only=False
)

cached_workbook = load_workbook(
    file,
    read_only=True,
    data_only=True
)

records = []

def serialize_value(value):

    if value is None:
        return None

    return str(value)

# ==================================================
# STEP 3: EXTRACT CELL-LEVEL RECORDS
# ==================================================

for sheet_name, dimensions in sheet_dimensions.items():

    max_row, max_col = dimensions

    formula_sheet = formula_workbook[sheet_name]
    cached_sheet = cached_workbook[sheet_name]

    formula_rows = formula_sheet.iter_rows(
        min_row=1,
        min_col=1,
        max_row=max_row,
        max_col=max_col
    )

    cached_rows = cached_sheet.iter_rows(
        min_row=1,
        min_col=1,
        max_row=max_row,
        max_col=max_col
    )

    for row_number, rows in enumerate(
        zip(formula_rows, cached_rows),
        start=1
    ):

        formula_row, cached_row = rows

        for column_number, cells in enumerate(
            zip(formula_row, cached_row),
            start=1
        ):

            formula_cell, cached_cell = cells

            column_letter = get_column_letter(
                column_number
            )

            coordinate = (
                column_letter + str(row_number)
            )

            is_formula = formula_cell.data_type == "f"

            formula_text = None

            if is_formula:

                formula_text = getattr(
                    formula_cell.value,
                    "text",
                    formula_cell.value
                )

            records.append({
                "source_file": filename,
                "source_sheet": sheet_name,
                "source_row": row_number,
                "source_column": column_number,
                "source_column_letter": column_letter,
                "cell_coordinate": coordinate,
                "original_value": serialize_value(
                    formula_text
                    if is_formula
                    else formula_cell.value
                ),
                "cached_value": serialize_value(
                    cached_cell.value
                ),
                "original_data_type": formula_cell.data_type,
                "cached_data_type": cached_cell.data_type,
                "formula_text": serialize_value(formula_text),
                "is_formula_flag": is_formula,
                "cached_error_flag": cached_cell.data_type == "e",
                "missing_cache_flag": (
                    is_formula
                    and cached_cell.value is None
                ),
                "blank_cell_flag": (
                    formula_cell.value is None
                    and cached_cell.value is None
                )
            })

    print(f"Ingested worksheet: {sheet_name}")

formula_workbook.close()
cached_workbook.close()

bronze = pd.DataFrame(records)

# ==================================================
# STEP 4: STANDARDIZE STORAGE TYPES
# ==================================================

integer_columns = [
    "source_row",
    "source_column"
]

flag_columns = [
    "is_formula_flag",
    "cached_error_flag",
    "missing_cache_flag",
    "blank_cell_flag"
]

for column in bronze.columns:

    if column in integer_columns:
        bronze[column] = bronze[column].astype("Int64")

    elif column in flag_columns:
        bronze[column] = bronze[column].astype("boolean")

    else:
        bronze[column] = bronze[column].astype("string")

# ==================================================
# STEP 5: VALIDATE SOURCE LINEAGE
# ==================================================

expected_cells = sum(
    rows * columns
    for rows, columns in sheet_dimensions.values()
)

assert len(bronze) == expected_cells
assert len(bronze.columns) == 15
assert bronze["source_sheet"].nunique() == 8

assert not bronze.duplicated([
    "source_file",
    "source_sheet",
    "cell_coordinate"
]).any()

# ==================================================
# STEP 6: VALIDATE KNOWN FORMULA ERRORS
# ==================================================

audit_expectations = {
    "ETR Summary": (15, 11),
    "ETR Strategy": (63, 63),
    "ETR Matrix": (170, 116)
}

for sheet_name, expected in audit_expectations.items():

    subset = bronze.loc[
        bronze["source_sheet"].eq(sheet_name)
    ]

    formula_count = subset["is_formula_flag"].sum()

    error_count = (
        subset["is_formula_flag"]
        & subset["cached_error_flag"]
    ).sum()

    assert formula_count == expected[0]
    assert error_count == expected[1]

# ==================================================
# STEP 7: SUMMARIZE INGESTION
# ==================================================

print("\n--- ETR Strategy Bronze Summary ---")

summary = bronze.groupby("source_sheet").agg(
    cells=("cell_coordinate", "size"),
    blank_cells=("blank_cell_flag", "sum"),
    formulas=("is_formula_flag", "sum"),
    cached_errors=("cached_error_flag", "sum"),
    missing_caches=("missing_cache_flag", "sum")
)

print(summary.to_string())

# ==================================================
# STEP 8: SAVE BRONZE TABLE
# ==================================================

output_path = (
    BRONZE_DIR / "bronze_etr_strategy_cells.parquet"
)

bronze.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, bronze)

print("\n--- Bronze ETR Strategy Validation ---")

print(f"Total worksheets: {saved_df['source_sheet'].nunique()}")
print(f"Total cell records: {len(saved_df):,}")
print(f"Total columns: {len(saved_df.columns)}")
print(f"Total formulas: {saved_df['is_formula_flag'].sum()}")
print(f"Total cached errors: {saved_df['cached_error_flag'].sum()}")

print(
    f"File size: "
    f"{output_path.stat().st_size / 1024**2:.2f} MB"
)

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
