
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

df = pd.read_parquet(BRONZE_DIR / "bronze_outages.parquet")

results = []

for column in df.columns:

    values = df[column].astype("string")

    nulls = values.isna().sum()
    blanks = values.str.strip().eq("").sum()
    literal_nulls = values.str.strip().str.lower().eq("null").sum()

    total_missing = nulls + blanks + literal_nulls

    results.append({
        "column": column,
        "nulls": nulls,
        "blanks": blanks,
        "literal_nulls": literal_nulls,
        "total_missing": total_missing,
        "missing_pct": round(total_missing / len(df) * 100, 2)
    })

profile = pd.DataFrame(results)

print(profile.to_string(index=False))
