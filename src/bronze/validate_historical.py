
from pathlib import Path
import duckdb

ROOT_DIR = Path(__file__).resolve().parents[2]
BRONZE_DIR = ROOT_DIR / "data" / "bronze"

tables = {
    "bronze_outages": 155545,
    "bronze_incident_etr": 298920
}

con = duckdb.connect()

for table, expected_count in tables.items():

    file_path = BRONZE_DIR / f"{table}.parquet"

    result = con.execute("""
        SELECT
            COUNT(*) AS total_records,
            COUNT(DISTINCT source_row) AS unique_source_rows,
            MIN(source_row) AS first_source_row,
            MAX(source_row) AS last_source_row
        FROM read_parquet(?)
    """, [str(file_path)]).fetchdf()

    print(f"\n--- {table} ---")
    print(result.to_string(index=False))

    row = result.iloc[0]

    passed = (
        row["total_records"] == expected_count
        and row["unique_source_rows"] == expected_count
        and row["first_source_row"] == 2
        and row["last_source_row"] == expected_count + 1
    )

    print(f"Validation: {'PASSED' if passed else 'FAILED'}")

con.close()
