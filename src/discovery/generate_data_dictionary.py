
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
SILVER_DIR = ROOT_DIR / "data" / "silver"
DOCS_DIR = ROOT_DIR / "docs"

dictionary = []

# Discover all Silver tables
for file in sorted(SILVER_DIR.glob("*.parquet")):

    df = pd.read_parquet(file)

    for column in df.columns:

        dictionary.append({
            "table_name": file.stem,
            "column_name": column,
            "data_type": str(df[column].dtype),
            "total_records": len(df),
            "missing_records": df[column].isna().sum(),
            "missing_pct": round(
                df[column].isna().mean() * 100, 4
            ),
            "distinct_values": df[column].nunique()
        })

data_dictionary = pd.DataFrame(dictionary)

output_path = DOCS_DIR / "data_dictionary.csv"

data_dictionary.to_csv(output_path, index=False)

print("\n--- Data Dictionary Summary ---")
print(f"Total tables: {data_dictionary['table_name'].nunique()}")
print(f"Total columns: {len(data_dictionary)}")
print(f"Saved to: {output_path}")
