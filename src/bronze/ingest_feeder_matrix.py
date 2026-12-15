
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
# STEP 5: SAVE BRONZE TABLE
# ==================================================

output_path = BRONZE_DIR / "bronze_feeder_matrix.parquet"

bronze.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, bronze)

print("\n--- Bronze Feeder Matrix Validation ---")

print(f"Total records: {len(saved_df):,}")
print(f"Total columns: {len(saved_df.columns)}")
print(f"Source workbooks: {saved_df['source_file'].nunique()}")
print(f"File size: {output_path.stat().st_size / 1024**2:.2f} MB")

print("\n--- Records by Source ---")
print(saved_df["source_file"].value_counts().to_string())

print(f"\nSaved to: {output_path}")
print("Validation: PASSED")
