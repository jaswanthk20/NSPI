
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

BRONZE_DIR.mkdir(parents=True, exist_ok=True)

file = RAW_DIR / "RPP Storm List.xlsx"
sheet = "tbl_storm_events"

# Read source data without cleaning
df = pd.read_excel(
    file,
    sheet_name=sheet,
    dtype="string",
    keep_default_na=False
)

# Add source lineage
df["source_file"] = file.name
df["source_sheet"] = sheet
df["source_row"] = range(2, len(df) + 2)

# Save Bronze table
output_path = BRONZE_DIR / "bronze_storm_events.parquet"

df.to_parquet(
    output_path,
    index=False,
    compression="snappy"
)

# Validate saved table
saved_df = pd.read_parquet(output_path)

pd.testing.assert_frame_equal(saved_df, df)

assert len(saved_df) == 200
assert len(saved_df.columns) == 17
assert saved_df["source_row"].is_unique

print("\n--- Bronze Storm Events Validation ---")
print(f"Records: {len(saved_df):,}")
print(f"Columns: {len(saved_df.columns)}")
print(f"First source row: {saved_df['source_row'].min()}")
print(f"Last source row: {saved_df['source_row'].max()}")
print(f"Saved to: {output_path}")

print("\nValidation: PASSED")
