
from pathlib import Path
import pandas as pd

# 1. Define project paths
ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file_path = RAW_DIR / "Outage and ETR data 2016 - 2025.xlsx"

# 2. Load datasets
outages = pd.read_excel(
    file_path,
    sheet_name="Outages 2016-2025",
    usecols=["Index"],
    dtype={"Index": "string"}
)

etr = pd.read_excel(
    file_path,
    sheet_name="Incident and ETR",
    usecols=["Incident"],
    dtype={"Incident": "string"}
)

# 3. Profile individual datasets
datasets = [
    ("Outages", outages, "Index"),
    ("Incident and ETR", etr, "Incident")
]

for name, df, column in datasets:

    ids = df[column].str.strip()
    valid_ids = ids.dropna()
    valid_ids = valid_ids[valid_ids != ""]

    counts = valid_ids.value_counts()

    print(f"\nDataset: {name}")
    print(f"Total records: {len(df):,}")
    print(f"Missing IDs: {len(df) - len(valid_ids):,}")
    print(f"Unique IDs: {valid_ids.nunique():,}")
    print(f"IDs occurring more than once: {(counts > 1).sum():,}")
    print(f"Maximum records per ID: {counts.max()}")

# 4. Identify distinct incident IDs
outage_ids = set(outages["Index"].str.strip().dropna()) - {""}
etr_ids = set(etr["Incident"].str.strip().dropna()) - {""}

# 5. Compare incident IDs
matched_ids = outage_ids & etr_ids
outage_only = outage_ids - etr_ids
etr_only = etr_ids - outage_ids

print("\n--- Relationship Analysis ---")

print(f"Matched IDs: {len(matched_ids):,}")
print(f"Outage-only IDs: {len(outage_only):,}")
print(f"ETR-only IDs: {len(etr_only):,}")

print(f"Outage match rate: {len(matched_ids) / len(outage_ids):.2%}")
print(f"ETR match rate: {len(matched_ids) / len(etr_ids):.2%}")


# Count records per incident ID
outage_counts = outages["Index"].str.strip().value_counts()
etr_counts = etr["Incident"].str.strip().value_counts()

# Combine counts for matched incidents
relationships = pd.DataFrame({
    "outage_count": outage_counts,
    "etr_count": etr_counts
}).dropna().astype(int)

# Classify relationships
one_to_one = relationships[
    (relationships["outage_count"] == 1) &
    (relationships["etr_count"] == 1)
]

one_to_many = relationships[
    (relationships["outage_count"] == 1) &
    (relationships["etr_count"] > 1)
]

many_to_one = relationships[
    (relationships["outage_count"] > 1) &
    (relationships["etr_count"] == 1)
]

many_to_many = relationships[
    (relationships["outage_count"] > 1) &
    (relationships["etr_count"] > 1)
]

print("\n--- Cardinality Analysis ---")
print(f"One-to-one: {len(one_to_one):,}")
print(f"One-to-many: {len(one_to_many):,}")
print(f"Many-to-one: {len(many_to_one):,}")
print(f"Many-to-many: {len(many_to_many):,}")

print(f"Total matched IDs: {len(relationships):,}")
