
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

df = pd.read_parquet(
    BRONZE_DIR / "bronze_incident_etr.parquet"
)

# Profile missing values
results = []

for column in ["Incident", "ETR"]:

    values = df[column].astype("string").str.strip()

    results.append({
        "column": column,
        "nulls": values.isna().sum(),
        "blanks": values.eq("").sum(),
        "literal_nulls": values.str.lower().eq("null").sum()
    })

print("\n--- Missing Value Assessment ---")
print(pd.DataFrame(results).to_string(index=False))

# Assess timestamp validity
values = df["ETR"].str.strip()

missing = (
    values.isna()
    | values.str.lower().isin(["", "null"])
)

parsed = pd.to_datetime(
    values.mask(missing),
    format="ISO8601",
    errors="coerce"
)

invalid = parsed.isna() & ~missing

print("\n--- ETR Timestamp Assessment ---")
print(f"Total records: {len(df):,}")
print(f"Missing ETR: {missing.sum():,}")
print(f"Invalid ETR: {invalid.sum():,}")
print(f"Valid ETR: {parsed.notna().sum():,}")
print(f"Earliest ETR: {parsed.min()}")
print(f"Latest ETR: {parsed.max()}")

print("\n--- Sample Invalid Records ---")
print(df.loc[invalid].head(10).to_string(index=False))


# ==================================================
# DATE RANGE ASSESSMENT
# ==================================================

before_2016 = parsed < pd.Timestamp("2016-01-01")
after_2025 = parsed >= pd.Timestamp("2026-01-01")

print("\n--- Date Range Assessment ---")

print(f"ETRs before 2016: {before_2016.sum():,}")
print(f"ETRs after 2025: {after_2025.sum():,}")

print("\n--- ETR Distribution by Year ---")
print(parsed.dt.year.value_counts().sort_index())

print("\n--- Sample ETRs Before 2016 ---")
print(
    df.loc[before_2016, ["source_row", "Incident", "ETR"]]
    .head(10)
    .to_string(index=False)
)

print("\n--- Sample ETRs After 2025 ---")
print(
    df.loc[after_2025, ["source_row", "Incident", "ETR"]]
    .head(10)
    .to_string(index=False)
)

# ==================================================
# INCIDENT ID FORMAT ASSESSMENT
# ==================================================

valid_id_format = (
    df["Incident"]
    .str.strip()
    .str.fullmatch(r"INC\s+\d+", na=False)
)

print("\n--- Incident ID Format Assessment ---")

print(f"IDs matching pattern: {valid_id_format.sum():,}")
print(f"IDs not matching pattern: {(~valid_id_format).sum():,}")

print(
    df.loc[~valid_id_format, ["source_row", "Incident", "ETR"]]
    .head(20)
    .to_string(index=False)
)
