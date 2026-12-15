
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

matrices = {}

for file in sorted(RAW_DIR.glob("*.xlsx")):

    if file.name.startswith("~$"):
        continue

    with pd.ExcelFile(file) as workbook:

        for sheet in workbook.sheet_names:

            if sheet not in ["Feeder Matrix", "Feeder ETR Matrix"]:
                continue

            df = pd.read_excel(
                workbook,
                sheet_name=sheet,
                header=None,
                dtype="string",
                keep_default_na=False
            )

            # Assign temporary column names
            df = df.iloc[1:].copy()

            if sheet == "Feeder ETR Matrix":

                df.columns = [
                    "network_code",
                    "depot",
                    "region",
                    "etr_classification",
                    "class",
                    "customers"
                ]

            else:

                df.columns = [
                    "depot",
                    "network_code",
                    "etr_classification",
                    "class",
                    "customers",
                    "depot_secondary",
                    "unnamed_column"
                ]

            # Standardize whitespace for profiling only
            for column in df.columns:
                df[column] = df[column].str.strip()

            matrices[file.name] = df.copy()

            # Assess candidate network identifier
            codes = df["network_code"].replace("", pd.NA)

            customers = pd.to_numeric(
                df["customers"],
                errors="coerce"
            )

            invalid_customers = (
                df["customers"].ne("")
                & customers.isna()
            )

            print("\n" + "=" * 70)
            print(f"Workbook: {file.name}")
            print(f"Sheet: {sheet}")

            print("\n--- Network Identifier Assessment ---")
            print(f"Records: {len(df)}")
            print(f"Unique network codes: {codes.nunique()}")
            print(f"Missing network codes: {codes.isna().sum()}")
            print(
                f"Repeated network code records: "
                f"{(codes.notna() & codes.duplicated(keep=False)).sum()}"
            )
            print(f"Exact duplicate rows: {df.duplicated().sum()}")

            print("\n--- Customer Count Assessment ---")
            print(f"Missing: {df['customers'].eq('').sum()}")
            print(f"Invalid: {invalid_customers.sum()}")
            print(f"Zero customers: {(customers == 0).sum()}")
            print(f"Negative customers: {(customers < 0).sum()}")
            print(f"Minimum: {customers.min()}")
            print(f"Maximum: {customers.max()}")

            print("\n--- ETR Classification Distribution ---")
            print(df["etr_classification"].value_counts(dropna=False))

            print("\n--- Class Distribution ---")
            print(df["class"].value_counts(dropna=False))

            if "depot_secondary" in df.columns:

                print("\n--- Additional Column Assessment ---")

                print(
                    "Depot disagreements:",
                    (df["depot"] != df["depot_secondary"]).sum()
                )

                print(
                    "Nonblank unnamed values:",
                    df["unnamed_column"].ne("").sum()
                )

# ==================================================
# COMPARE DECEMBER SNAPSHOTS
# ==================================================

dec_1600 = matrices[
    "Events by ETR 2025.12.04 1600 All Events.xlsx"
]

dec_1700 = matrices[
    "Events by ETR 2025.12.04 1700 All Events.xlsx"
]

columns = dec_1600.columns.tolist()

a = dec_1600.sort_values(columns).reset_index(drop=True)
b = dec_1700.sort_values(columns).reset_index(drop=True)

print("\n--- December Snapshot Comparison ---")

print(f"16:00 records: {len(a)}")
print(f"17:00 records: {len(b)}")
print(f"Identical matrix contents: {a.equals(b)}")

print("\nProfiling completed.")


# ==================================================
# CROSS-SNAPSHOT NETWORK COMPARISON
# ==================================================

from itertools import combinations

snapshots = {
    "Dec 4 2025": matrices[
        "Events by ETR 2025.12.04 1700 All Events.xlsx"
    ],
    "Jan 18 2026": matrices[
        "2026-003 Events by ETR 2026-01-18 0900.xlsx"
    ],
    "Jan 19 2026": matrices[
        "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
    ]
}

for (name_a, df_a), (name_b, df_b) in combinations(
    snapshots.items(), 2
):

    codes_a = set(df_a["network_code"])
    codes_b = set(df_b["network_code"])

    common_codes = codes_a & codes_b

    print(f"\n--- {name_a} vs {name_b} ---")

    print(f"Common network codes: {len(common_codes)}")
    print(f"Only in {name_a}: {len(codes_a - codes_b)}")
    print(f"Only in {name_b}: {len(codes_b - codes_a)}")

    print(
        f"Network overlap: "
        f"{len(common_codes) / len(codes_a | codes_b):.2%}"
    )

    print(f"\nCodes only in {name_a}:")
    print(sorted(codes_a - codes_b))

    print(f"\nCodes only in {name_b}:")
    print(sorted(codes_b - codes_a))

    # Compare attributes for common network codes
    a = df_a.set_index("network_code").loc[
        sorted(common_codes)
    ]

    b = df_b.set_index("network_code").loc[
        sorted(common_codes)
    ]

    attributes = [
        "depot",
        "region",
        "etr_classification",
        "class",
        "customers"
    ]

    print("\n--- Attribute Differences ---")

    for column in attributes:

        if column not in a.columns or column not in b.columns:
            continue

        left = a[column].copy()
        right = b[column].copy()

        # Normalize spelling differences for comparison
        if column in ["etr_classification", "class"]:
            left = left.replace("City Center", "City Centre")
            right = right.replace("City Center", "City Centre")

        if column == "customers":
            left = pd.to_numeric(left, errors="coerce")
            right = pd.to_numeric(right, errors="coerce")

        different = ~(
            left.eq(right).fillna(False)
            | (left.isna() & right.isna())
        )

        print(f"{column}: {different.sum()} differences")

# ==================================================
# INVESTIGATE UNNAMED COLUMN
# ==================================================

jan_19 = snapshots["Jan 19 2026"]

print("\n--- Nonblank Unnamed Column Records ---")

print(
    jan_19.loc[
        jan_19["unnamed_column"].ne("")
    ].to_string(index=False)
)

print("\n--- Missing ETR Classifications ---")

print(
    jan_19.loc[
        jan_19["etr_classification"].eq("")
    ].to_string(index=False)
)

# ==================================================
# OVERALL NETWORK COVERAGE
# ==================================================

all_codes = set().union(*[
    set(df["network_code"])
    for df in snapshots.values()
])

common_to_all = set.intersection(*[
    set(df["network_code"])
    for df in snapshots.values()
])

print("\n--- Overall Network Coverage ---")

print(f"Total distinct network codes: {len(all_codes)}")
print(f"Codes present in all snapshots: {len(common_to_all)}")

print("\nProfiling completed.")


# ==================================================
# HISTORICAL OUTAGE NETWORK RELATIONSHIPS
# ==================================================

SILVER_DIR = ROOT_DIR / "data" / "silver"

outages = pd.read_parquet(
    SILVER_DIR / "silver_outages.parquet"
)

def normalize_code(series):
    return (
        series.astype("string")
        .str.strip()
        .str.upper()
        .replace("", pd.NA)
    )

source = normalize_code(outages["source"])
feeder = normalize_code(outages["feeder"])
feeder_section = normalize_code(outages["feeder_section"])

# Construct possible network identifiers
candidates = pd.DataFrame({
    "source": source,
    "feeder": feeder,
    "feeder_section": feeder_section,
    "source_feeder": source.str.cat(feeder, sep="-")
})

print("\n--- Historical Network Samples ---")
print(candidates.head(20).to_string(index=False))

# Use December and January 18 reference matrices
reference_codes = set()

for name in ["Dec 4 2025", "Jan 18 2026"]:

    codes = normalize_code(
        snapshots[name]["network_code"]
    ).dropna()

    reference_codes.update(
        codes[~codes.str.contains(";", regex=False)]
    )

print("\n--- Reference Network Coverage ---")
print(f"Distinct reference codes: {len(reference_codes)}")

# Compare potential matching keys
results = []

for column in candidates.columns:

    values = candidates[column]
    matched = values.isin(reference_codes)

    results.append({
        "candidate_key": column,
        "missing_records": values.isna().sum(),
        "distinct_codes": values.nunique(),
        "matched_distinct_codes": values[matched].nunique(),
        "matched_records": matched.sum(),
        "coverage_pct": matched.mean() * 100
    })

comparison = pd.DataFrame(results)

print("\n--- Historical Network Matching Results ---")

print(
    comparison.sort_values(
        "matched_records",
        ascending=False
    ).round(2).to_string(index=False)
)

# Investigate strongest matching key
best_key = comparison.loc[
    comparison["matched_records"].idxmax(),
    "candidate_key"
]

print(f"\nHighest-coverage candidate key: {best_key}")

unmatched = candidates.loc[
    ~candidates[best_key].isin(reference_codes),
    best_key
]

print("\n--- Top 20 Unmatched Network Codes ---")

print(
    unmatched.value_counts(dropna=False)
    .head(20)
    .to_string()
)

print("\n--- Relationship Validation ---")

assert len(candidates) == len(outages)

print(f"Historical outage records: {len(outages):,}")
print("Validation: PASSED")


# ==================================================
# SOURCE VS FEEDER RELATIONSHIP
# ==================================================

source_matched = source.isin(reference_codes)
feeder_matched = feeder.isin(reference_codes)

same_code = source.eq(feeder).fillna(False)

both_matched = source_matched & feeder_matched

conflicting_codes = both_matched & ~same_code

print("\n--- Source vs Feeder Comparison ---")

print(f"Identical identifiers: {same_code.sum():,}")
print(f"Both matched: {both_matched.sum():,}")
print(f"Only source matched: {(source_matched & ~feeder_matched).sum():,}")
print(f"Only feeder matched: {(~source_matched & feeder_matched).sum():,}")
print(f"Neither matched: {(~source_matched & ~feeder_matched).sum():,}")

print(
    f"Both matched but different identifiers: "
    f"{conflicting_codes.sum():,}"
)

print("\n--- Top 20 Conflicting Identifier Pairs ---")

print(
    candidates.loc[
        conflicting_codes,
        ["source", "feeder"]
    ].value_counts().head(20).to_string()
)

# ==================================================
# INVESTIGATE JANUARY 19 ADDITIONAL COVERAGE
# ==================================================

jan19_codes = normalize_code(
    snapshots["Jan 19 2026"]["network_code"]
).dropna()

# Exclude combined identifiers
jan19_codes = set(
    jan19_codes[
        ~jan19_codes.str.contains(";", regex=False)
    ]
)

additional_codes = jan19_codes - reference_codes

additional_matches = (
    ~source_matched
    & source.isin(additional_codes)
)

print("\n--- January 19 Additional Coverage ---")

print(
    f"Additional matched outage records: "
    f"{additional_matches.sum():,}"
)

print(
    source[additional_matches]
    .value_counts()
    .to_string()
)

# ==================================================
# REMAINING UNMATCHED IDENTIFIERS
# ==================================================

expanded_reference_codes = (
    reference_codes | jan19_codes
)

expanded_matched = source.isin(
    expanded_reference_codes
)

print("\n--- Expanded Reference Coverage ---")

print(f"Reference codes: {len(expanded_reference_codes)}")
print(f"Matched records: {expanded_matched.sum():,}")
print(f"Unmatched records: {(~expanded_matched).sum():,}")
print(f"Coverage: {expanded_matched.mean():.2%}")

print("\n--- Remaining Unmatched Source Codes ---")

print(
    source[~expanded_matched]
    .value_counts(dropna=False)
    .to_string()
)

assert len(source) == len(outages)

print("\nValidation: PASSED")
