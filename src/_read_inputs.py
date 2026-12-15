"""Read original Excel files without a persistent intermediate data layer.

Extraction rules are carried over from the validated December 2026 pipeline.
An in-memory Parquet round trip retains the former reader's dtype semantics.
"""
from pathlib import Path
from io import BytesIO
import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw"
CLEANED_DIR = ROOT / "data" / "cleaned"
DOCS_DIR = ROOT / "docs"

def prepare_directories():
    CLEANED_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_DIR.mkdir(parents=True, exist_ok=True)

def normalize_storage(df):
    buffer = BytesIO()
    df.to_parquet(buffer, index=False, compression="snappy")
    buffer.seek(0)
    return pd.read_parquet(buffer)

def read_historical(sheet):
    file = RAW_DIR / "Outage and ETR data 2016 - 2025.xlsx"
    df = pd.read_excel(file, sheet_name=sheet, dtype="string", keep_default_na=False)
    df["source_file"] = file.name
    df["source_sheet"] = sheet
    df["source_row"] = range(2, len(df) + 2)
    return normalize_storage(df)

def read_storm_events():
    file = RAW_DIR / "RPP Storm List.xlsx"
    sheet = "tbl_storm_events"
    df = pd.read_excel(file, sheet_name=sheet, dtype="string", keep_default_na=False)
    df["source_file"] = file.name
    df["source_sheet"] = sheet
    df["source_row"] = range(2, len(df) + 2)
    assert df.shape == (200, 17)
    assert df["source_row"].is_unique
    return normalize_storage(df)

def read_feeder_matrix():
    sources = [
        (
            "Events by ETR 2025.12.04 1600 All Events.xlsx",
            "Feeder ETR Matrix",
            461
        ),
        (
            "Events by ETR 2025.12.04 1700 All Events.xlsx",
            "Feeder ETR Matrix",
            461
        ),
        (
            "2026-003 Events by ETR 2026-01-18 0900.xlsx",
            "Feeder ETR Matrix",
            465
        ),
        (
            "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx",
            "Feeder Matrix",
            435
        )
    ]

    # ==================================================
    # STEP 2: INGEST ORIGINAL RECORDS
    # ==================================================

    records = []

    for filename, sheet, expected_rows in sources:

        raw = pd.read_excel(
            RAW_DIR / filename,
            sheet_name=sheet,
            header=None,
            dtype="string",
            keep_default_na=False
        )

        if sheet == "Feeder ETR Matrix":

            columns = [
                "Source",
                "Depot",
                "Region",
                "Recommended ETR Classification",
                "Class",
                "Customers"
            ]

            expected_headers = columns

        else:

            columns = [
                "Depot",
                "Segment",
                "Recommended ETR Classification",
                "Class",
                "Customers",
                "Depot__2",
                "Unnamed_Column"
            ]

            expected_headers = [
                "Depot",
                "Segment",
                "Recommended ETR Classification",
                "Class",
                "Customers",
                "Depot",
                ""
            ]

        actual_headers = (
            raw.iloc[0].fillna("").str.strip().tolist()
        )

        assert actual_headers == expected_headers

        df = raw.iloc[1:].copy()
        df.columns = columns

        # Preserve source lineage
        df["source_file"] = filename
        df["source_sheet"] = sheet
        df["source_row"] = df.index + 1

        assert len(df) == expected_rows

        records.append(df)

        print(f"\nWorkbook: {filename}")
        print(f"Sheet: {sheet}")
        print(f"Records ingested: {len(df):,}")

    # ==================================================
    # STEP 3: COMBINE BRONZE RECORDS
    # ==================================================

    bronze = pd.concat(records, ignore_index=True)

    for column in bronze.columns:
        if column != "source_row":
            bronze[column] = bronze[column].astype("string")

    # ==================================================
    # STEP 4: VALIDATE
    # ==================================================

    assert len(bronze) == 1822
    assert len(bronze.columns) == 12

    assert not bronze.duplicated(
        ["source_file", "source_sheet", "source_row"]
    ).any()

    # ==================================================
    return normalize_storage(bronze)

def read_operational():
    sources = [
        (
            "Events by ETR 2025.12.04 1600 All Events.xlsx",
            "Active Event Data",
            2129,
            16
        ),
        (
            "Events by ETR 2025.12.04 1700 All Events.xlsx",
            "Active Event Data",
            2129,
            16
        ),
        (
            "2026-003 Events by ETR 2026-01-18 0900.xlsx",
            "Active Event Data",
            883,
            16
        ),
        (
            "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx",
            "Infoview Export",
            45,
            37
        )
    ]

    active_records = []
    infoview_records = []

    # ==================================================
    # STEP 2: INGEST ORIGINAL RECORDS
    # ==================================================

    for filename, sheet, expected_rows, expected_columns in sources:

        df = pd.read_excel(
            RAW_DIR / filename,
            sheet_name=sheet,
            dtype="string",
            keep_default_na=False
        )

        df.columns = df.columns.str.strip()

        assert len(df) == expected_rows
        assert len(df.columns) == expected_columns

        # Preserve source lineage
        df["source_file"] = filename
        df["source_sheet"] = sheet
        df["source_row"] = df.index + 2

        if sheet == "Active Event Data":
            active_records.append(df)
        else:
            infoview_records.append(df)

        print(f"\nWorkbook: {filename}")
        print(f"Sheet: {sheet}")
        print(f"Records ingested: {len(df):,}")

    # ==================================================
    # STEP 3: COMBINE RECORDS BY TABLE TYPE
    # ==================================================

    bronze_active = pd.concat(
        active_records,
        ignore_index=True
    )

    bronze_infoview = pd.concat(
        infoview_records,
        ignore_index=True
    )

    # ==================================================
    for df, expected in [(bronze_active, (5141, 20)), (bronze_infoview, (45, 40))]:
        for column in df.columns:
            if column != "source_row":
                df[column] = df[column].astype("string")
        assert df.shape == expected
        assert not df.duplicated(["source_file", "source_sheet", "source_row"]).any()
    return (normalize_storage(bronze_active), normalize_storage(bronze_infoview))

def read_strategy_cells():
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
    return normalize_storage(bronze)

def read_remaining_cells():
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
    return normalize_storage(bronze)

def read_input(name):
    if name == "outages":
        return read_historical("Outages 2016-2025")
    if name == "incident_etr":
        return read_historical("Incident and ETR")
    if name == "storm_events":
        return read_storm_events()
    if name == "feeder_matrix":
        return read_feeder_matrix()
    if name in {"active_events", "infoview_export"}:
        return read_operational()[0 if name == "active_events" else 1]
    if name == "etr_strategy_cells":
        return read_strategy_cells()
    if name == "remaining_workbook_cells":
        return read_remaining_cells()
    raise ValueError(f"Unknown input: {name}")
