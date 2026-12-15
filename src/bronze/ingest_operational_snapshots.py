
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

BRONZE_DIR.mkdir(parents=True, exist_ok=True)

# ==================================================
# STEP 1: DEFINE SOURCE CONFIGURATIONS
# ==================================================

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
# STEP 4: SAVE AND VALIDATE BRONZE TABLES
# ==================================================

def save_bronze(df, table_name, expected_rows, expected_columns):

    for column in df.columns:

        if column != "source_row":
            df[column] = df[column].astype("string")

    assert len(df) == expected_rows
    assert len(df.columns) == expected_columns

    assert not df.duplicated([
        "source_file",
        "source_sheet",
        "source_row"
    ]).any()

    output_path = BRONZE_DIR / f"{table_name}.parquet"

    df.to_parquet(
        output_path,
        index=False,
        compression="snappy"
    )

    saved_df = pd.read_parquet(output_path)

    pd.testing.assert_frame_equal(saved_df, df)

    print(f"\n--- {table_name} Validation ---")
    print(f"Total records: {len(saved_df):,}")
    print(f"Total columns: {len(saved_df.columns)}")
    print(f"Source workbooks: {saved_df['source_file'].nunique()}")
    print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")

    print("\nRecords by source:")
    print(saved_df["source_file"].value_counts().to_string())

    print(f"\nSaved to: {output_path}")
    print("Validation: PASSED")


save_bronze(
    bronze_active,
    "bronze_active_events",
    5141,
    20
)

save_bronze(
    bronze_infoview,
    "bronze_infoview_export",
    45,
    40
)
