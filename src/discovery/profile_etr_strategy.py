
from pathlib import Path
from datetime import datetime, date
from collections import Counter
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter
import re
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"

file = RAW_DIR / (
    "ETR Storm Jan 19 2026 Heavy Snow ETR REV 5.xlsx"
)

# Load formulas and cached calculation results separately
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

# ==================================================
# STEP 1: PROFILE ETR SUMMARY
# ==================================================

sheet = cached["ETR Summary"]

records = []
current_profile = None

for row in sheet.iter_rows(
    min_row=3,
    max_row=79,
    max_col=18
):

    values = [cell.value for cell in row]

    if values[0] is not None:
        current_profile = " ".join(
            str(values[0]).split()
        )

    records.append({
        "source_row": row[1].row,
        "etr_profile": current_profile,
        "customer_band": values[1],
        "cause_code": values[2],
        "rev_1": values[10],
        "rev_2": values[11],
        "rev_3": values[12],
        "rev_4": values[13],
        "rev_5": values[14],
        "event_count": values[15],
        "customer_count": values[16]
    })

summary = pd.DataFrame(records)

print("\n--- ETR Summary Profile Distribution ---")

print(
    summary["etr_profile"]
    .value_counts(dropna=False)
    .to_string()
)

print("\n--- Customer Band Distribution ---")

print(
    summary["customer_band"]
    .value_counts(dropna=False)
    .to_string()
)

print("\n--- Summary Profile Validation ---")

print(f"Profile-band rows: {len(summary)}")
print(f"Distinct profiles: {summary['etr_profile'].nunique()}")

print(
    f"Duplicate profile-band pairs: "
    f"{summary.duplicated(['etr_profile', 'customer_band']).sum()}"
)

# ==================================================
# STEP 2: CLASSIFY ETR REVISION VALUES
# ==================================================

def classify_etr(value):

    if pd.isna(value):
        return "missing"

    if isinstance(value, (datetime, date)):
        return "fixed_datetime"

    text = str(value).strip()

    if not text:
        return "missing"

    if text.upper() == "DEFAULT":
        return "default_instruction"

    if re.fullmatch(
        r"\d+(?:\.\d+)?\s*hours?\s*elapsed",
        text,
        flags=re.IGNORECASE
    ):
        return "elapsed_hours"

    if text in [
        "#N/A", "#VALUE!", "#REF!",
        "#DIV/0!", "#NAME?", "#NUM!", "#NULL!"
    ]:
        return "excel_error"

    if re.match(r"^\d{4}-\d{2}-\d{2}", text):
        parsed = pd.to_datetime(text, errors="coerce")

        if pd.notna(parsed):
            return "fixed_datetime"

    return "other_unclassified"


revision_columns = [
    "rev_1", "rev_2", "rev_3",
    "rev_4", "rev_5"
]

revisions = summary.melt(
    id_vars=[
        "source_row",
        "etr_profile",
        "customer_band"
    ],
    value_vars=revision_columns,
    var_name="revision",
    value_name="etr_value"
)

revisions["etr_type"] = (
    revisions["etr_value"].map(classify_etr)
)

print("\n--- ETR Assignment Types by Revision ---")

print(
    pd.crosstab(
        revisions["revision"],
        revisions["etr_type"]
    ).to_string()
)

print("\n--- Distinct ETR Values by Revision ---")

for revision in revision_columns:

    print(f"\n{revision}")

    print(
        revisions.loc[
            revisions["revision"].eq(revision),
            "etr_value"
        ].astype("string")
        .value_counts(dropna=False)
        .to_string()
    )

# ==================================================
# STEP 3: INSPECT EXCEL FORMULAS AND CACHED VALUES
# ==================================================

target_sheets = {
    "ETR Summary": (83, 18),
    "ETR Strategy": (108, 4),
    "ETR Matrix": (55, 12)
}

for sheet_name, dimensions in target_sheets.items():

    max_row, max_col = dimensions

    formula_sheet = formulas[sheet_name]
    cached_sheet = cached[sheet_name]

    formula_count = 0
    missing_cache_count = 0
    error_count = 0

    column_counts = Counter()
    error_types = Counter()
    samples = {}

    formula_rows = formula_sheet.iter_rows(
        max_row=max_row,
        max_col=max_col
    )

    cached_rows = cached_sheet.iter_rows(
        max_row=max_row,
        max_col=max_col
    )

    for formula_row, cached_row in zip(
        formula_rows, cached_rows
    ):

        for cell, result in zip(
            formula_row, cached_row
        ):

            if cell.data_type != "f":
                continue

            formula_count += 1

            column = get_column_letter(cell.column)
            column_counts[column] += 1

            if result.value is None:
                missing_cache_count += 1

            if result.data_type == "e":
                error_count += 1
                error_types[str(result.value)] += 1

            if column not in samples:
                samples[column] = []

            if len(samples[column]) < 2:

                formula_text = getattr(
                    cell.value,
                    "text",
                    cell.value
                )

                samples[column].append({
                    "cell": cell.coordinate,
                    "formula": formula_text,
                    "cached_value": result.value
                })

    print("\n" + "=" * 70)
    print(f"Formula Audit: {sheet_name}")

    print(f"Total formulas: {formula_count}")
    print(f"Missing cached results: {missing_cache_count}")
    print(f"Cached Excel errors: {error_count}")

    print("\nFormulas by column:")
    print(dict(column_counts))

    print("\nExcel error types:")
    print(dict(error_types))

    print("\n--- Formula Samples ---")

    for column, entries in samples.items():

        for entry in entries:
            print(entry)

formulas.close()
cached.close()

# ==================================================
# FINAL VALIDATION
# ==================================================

assert len(summary) == 77
assert len(revisions) == 385
assert summary["etr_profile"].notna().all()
assert summary["customer_band"].notna().all()

assert not summary.duplicated([
    "etr_profile",
    "customer_band"
]).any()

print("\n--- ETR Strategy Profile Validation ---")
print(f"Profile-band rows: {len(summary)}")
print(f"Revision observations: {len(revisions)}")
print("Validation: PASSED")
