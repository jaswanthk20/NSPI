"""NSPI phase 1 exploratory data analysis. Run from the local NSPI repository.

Requires the existing src/create_database.py, validated Parquet files, and
DuckDB catalog. Produces local aggregate CSVs and optional charts only.
No source/Parquet/catalog changes, no network access, no Git operations.
"""
from pathlib import Path
from datetime import datetime
import argparse

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def summarize_duration(df, group):
    """Outage-record counts; statistics over nonmissing eligible durations."""
    groups = df.groupby(group, dropna=False, observed=True)
    return groups.agg(
        outage_records=("outage_record_id", "size"),
        distinct_incident_ids=("incident_id", "nunique"),
        eligible_duration_records=("eda_duration_hours", "count"),
        median_duration_hours=("eda_duration_hours", "median"),
        mean_duration_hours=("eda_duration_hours", "mean"),
        p90_duration_hours=("eda_duration_hours", lambda s: s.quantile(.9)),
        reported_ci_sum=("customer_interruptions", lambda s: s.sum(min_count=1)),
        reported_ch_sum=("customer_hours", lambda s: s.sum(min_count=1)),
    ).reset_index()


def historical_eda(outages, etrs, storms, save):
    # Retain records, including flagged duplicates, in raw descriptive totals.
    o = outages.copy()
    e = etrs.copy()
    o["begin_datetime"] = pd.to_datetime(o["begin_datetime"])
    o["restore_datetime"] = pd.to_datetime(o["restore_datetime"])
    e["etr_datetime"] = pd.to_datetime(e["etr_datetime"])
    elapsed = (o.restore_datetime - o.begin_datetime).dt.total_seconds() / 3600
    # Timestamp-based outcome; no arbitrary imputation or truncation.
    # Exclude flagged exact duplicate rows and impossible/missing timestamps.
    duration_ok = (
        elapsed.notna() & elapsed.ge(0)
        & ~o.exact_duplicate_flag.fillna(True)
    )
    o["eda_duration_hours"] = elapsed.where(duration_ok)
    o["year"] = o.begin_datetime.dt.year.astype("Int64")
    o["month"] = o.begin_datetime.dt.strftime("%Y-%m")
    o["hour_of_day"] = o.begin_datetime.dt.hour.astype("Int64")

    monthly = summarize_duration(o, "month").sort_values("month")
    save("outages_by_month", monthly)
    for group in ("year", "hour_of_day", "depot", "territory", "cea",
                  "problem_cause", "problem_device"):
        save(f"outages_by_{group}", summarize_duration(o, group))

    summary = pd.DataFrame([{
        "outage_records": len(o),
        "distinct_incident_ids": o.incident_id.replace("", pd.NA).nunique(),
        "missing_or_negative_elapsed_records": int((elapsed.isna() | elapsed.lt(0)).sum()),
        "exact_duplicate_flagged_records": int(o.exact_duplicate_flag.fillna(False).sum()),
        "duration_eligible_records": int(duration_ok.sum()),
        "median_duration_hours": o.eda_duration_hours.median(),
        "p90_duration_hours": o.eda_duration_hours.quantile(.9),
        "p95_duration_hours": o.eda_duration_hours.quantile(.95),
        "zero_eligible_duration_records": int(o.eda_duration_hours.eq(0).sum()),
        "duration_mismatch_flagged_records": int(o.duration_mismatch_flag.fillna(False).sum()),
        "reported_ci_sum_all_records": o.customer_interruptions.sum(min_count=1),
        "reported_ch_sum_all_records": o.customer_hours.sum(min_count=1),
    }])
    save("outage_summary", summary)

    # Compare recorded vs timestamp-derived duration without modifying either.
    comparison = pd.DataFrame({
        "recorded_duration_hours": o.duration_hours,
        "timestamp_duration_hours": elapsed,
        "absolute_difference_hours": (o.duration_hours - elapsed).abs(),
    })
    save("duration_comparison", comparison.describe().T.reset_index(names="measure"))

    # Incident_id is a potential business key, not a validated PK.
    for df in (o, e):
        df["incident_key"] = df.incident_id.astype("string").str.strip().replace("", pd.NA)
    oc = o.dropna(subset=["incident_key"]).groupby("incident_key").size()
    ec = e.dropna(subset=["incident_key"]).groupby("incident_key").size()
    counts = pd.concat([oc.rename("outage_rows"), ec.rename("etr_rows")], axis=1).fillna(0).astype("int64")
    counts["cardinality"] = "many_to_many"
    a, b = counts.outage_rows, counts.etr_rows
    counts.loc[a.eq(0), "cardinality"] = "etr_only"
    counts.loc[b.eq(0), "cardinality"] = "outage_only"
    counts.loc[a.eq(1) & b.eq(1), "cardinality"] = "one_to_one"
    counts.loc[a.eq(1) & b.gt(1), "cardinality"] = "one_to_many"
    counts.loc[a.gt(1) & b.eq(1), "cardinality"] = "many_to_one"
    counts["naive_inner_join_rows"] = a * b
    join_audit = counts.groupby("cardinality").agg(
        incident_ids=("cardinality", "size"),
        outage_rows=("outage_rows", "sum"),
        etr_rows=("etr_rows", "sum"),
        naive_inner_join_rows=("naive_inner_join_rows", "sum"),
    ).reset_index()
    save("incident_join_audit", join_audit)
    save("incident_key_quality", pd.DataFrame([{
        "outage_rows_without_key": int(o.incident_key.isna().sum()),
        "etr_rows_without_key": int(e.incident_key.isna().sum()),
        "outage_nonblank_distinct_ids": len(oc),
        "etr_nonblank_distinct_ids": len(ec),
        "matched_distinct_ids": int((a.gt(0) & b.gt(0)).sum()),
    }]))

    # Count distinct recorded estimate values, NOT the number of revisions.
    # Date-anomaly flags are excluded conservatively from this eligible subset.
    flag_cols = ["etr_missing_flag", "etr_invalid_flag",
                 "etr_placeholder_suspected_flag", "etr_before_2016_flag",
                 "etr_after_2025_flag"]
    e["eligible_etr"] = e.etr_datetime.notna()
    for col in flag_cols:
        e["eligible_etr"] &= ~e[col].fillna(True)
    e["eligible_etr_datetime"] = e.etr_datetime.where(e.eligible_etr)
    by_id = e.dropna(subset=["incident_key"]).groupby("incident_key").agg(
        recorded_rows=("etr_record_id", "size"),
        eligible_rows=("eligible_etr_datetime", "count"),
        distinct_eligible_estimates=("eligible_etr_datetime", "nunique"),
    )
    estimate_counts = by_id.groupby("distinct_eligible_estimates").agg(
        incident_ids=("recorded_rows", "size"),
        recorded_rows=("recorded_rows", "sum"),
    ).reset_index()
    save("etr_distinct_estimates_distribution", estimate_counts)

    # Every accepted key must occur exactly once in each original table.
    # This is a selected retrospective cohort, not a measure of first-ETR
    # performance, and not necessarily representative of all outages.
    one_to_one = counts.index[counts.cardinality.eq("one_to_one")]
    match = o.loc[o.incident_key.isin(one_to_one), [
        "incident_key", "year", "begin_datetime", "restore_datetime", "eda_duration_hours",
        "duration_mismatch_flag"
    ]].merge(e.loc[e.incident_key.isin(one_to_one), [
        "incident_key", "etr_datetime", "eligible_etr"
    ]], on="incident_key", validate="one_to_one")
    usable = (
        match.eda_duration_hours.notna()
        & match.eligible_etr
        & match.etr_datetime.ge(match.begin_datetime)
        & ~match.duration_mismatch_flag.fillna(True)
    )
    good = match.loc[usable].copy()
    # Positive error = actual restoration was AFTER the recorded estimate.
    good["signed_error_hours"] = (
        good.restore_datetime - good.etr_datetime
    ).dt.total_seconds() / 3600
    good["abs_error_hours"] = good.signed_error_hours.abs()

    def metrics(frame):
        return {
            "eligible_matched_records": len(frame),
            "mean_signed_error_hours": frame.signed_error_hours.mean(),
            "mean_absolute_error_hours": frame.abs_error_hours.mean(),
            "median_absolute_error_hours": frame.abs_error_hours.median(),
            "p90_absolute_error_hours": frame.abs_error_hours.quantile(.9),
            "actual_restored_after_recorded_etr_pct": 100 * frame.signed_error_hours.gt(0).mean(),
        }

    save("etr_retrospective_cohort", pd.DataFrame([{
        "one_to_one_matched_records": len(match),
        "excluded_records": len(match) - len(good),
        **metrics(good),
    }]))
    save("etr_retrospective_by_year", pd.DataFrame([
        {"year": year, **metrics(group)}
        for year, group in good.groupby("year", dropna=False)
    ], columns=["year", *metrics(good).keys()]))

    # Storm timeline proposals are unverified: no date-based outage attribution.
    for col in ("year", "weather_type_1", "event_day", "esrp_level"):
        save(f"storm_list_by_{col}",
             storms.groupby(col, dropna=False).size().reset_index(name="storm_list_records"))
    return o, monthly, estimate_counts, good


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-charts", action="store_true",
                        help="Skip matplotlib charts; CSV outputs are still produced.")
    args = parser.parse_args()
    import duckdb
    from create_database import SCHEMAS, DATABASE
    from validate_cleaned import EXPECTED

    if not DATABASE.is_file():
        raise SystemExit("Catalog missing: run python src/create_database.py first.")
    output = ROOT / "reports" / "eda" / datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    output.mkdir(parents=True, exist_ok=False)

    def save(name, frame):
        frame.to_csv(output / f"{name}.csv", index=False)

    def quote(identifier):
        return '"' + identifier.replace('"', '""') + '"'

    inventory, columns, flags = [], [], []
    historical = {}
    with duckdb.connect(str(DATABASE), read_only=True) as con:
        for schema, tables in SCHEMAS.items():
            for table in tables:
                qualified = f"{quote(schema)}.{quote(table)}"
                df = con.execute(f"SELECT * FROM {qualified}").df()
                n, p = df.shape
                if (n, p) != EXPECTED[table][:2]:
                    raise RuntimeError(f"{qualified} shape differs from validated release: {(n,p)}")
                inventory.append({"schema": schema, "table": table,
                                  "rows": n, "columns": p})
                for col in df:
                    s = df[col]
                    columns.append({"schema": schema, "table": table, "column": col,
                                    "dtype": str(s.dtype), "missing": int(s.isna().sum()),
                                    "missing_pct": s.isna().mean() * 100,
                                    "distinct_nonmissing": s.nunique()})
                    if pd.api.types.is_bool_dtype(s.dtype):
                        flags.append({"schema": schema, "table": table, "column": col,
                                      "true_records": int(s.fillna(False).sum()),
                                      "missing_records": int(s.isna().sum())})
                if schema == "historical":
                    historical[table] = df
                print(f"Profiled {schema}.{table}: {n:,} rows")
        save("table_inventory", pd.DataFrame(inventory))
        save("column_profile", pd.DataFrame(columns))
        save("boolean_flags", pd.DataFrame(flags))
        o, monthly, estimates, good = historical_eda(
            historical["outages"], historical["incident_etr"],
            historical["storm_events"], save)
        # Active-event snapshots are observations, not actual outcomes.
        active = con.sql("SELECT snapshot_id, incident_id, reported_customer_count FROM operational.active_events").df()
        save("active_events_by_snapshot", active.groupby("snapshot_id", dropna=False).agg(
            snapshot_records=("incident_id", "size"),
            distinct_incident_ids=("incident_id", "nunique"),
            reported_customer_sum=("reported_customer_count", lambda s: s.sum(min_count=1)),
        ).reset_index())

    if not args.no_charts:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:
            print("matplotlib not installed; skipping charts. CSVs are available.")
        else:
            def chart(name, fn):
                fig, ax = plt.subplots(figsize=(10, 5))
                fn(ax)
                fig.tight_layout()
                fig.savefig(output / f"{name}.png", dpi=160)
                plt.close(fig)

            m = monthly.dropna(subset=["month"]).copy()
            m["month"] = pd.to_datetime(m.month)
            def trend(ax):
                ax.plot(m.month, m.outage_records, color="#225A85")
                ax.set(title="Historical outage records by month", ylabel="Source records", xlabel="Month")
            chart("outage_monthly_trend", trend)
            def duration(ax):
                # Log10(1+h) retains zeros and displays long-tail records.
                import numpy as np
                hours = o.eda_duration_hours.dropna().astype(float)
                ax.hist(np.log10(1 + hours), bins=50, color="#225A85")
                ax.set(title="Timestamp-derived outage duration (eligible records)",
                       xlabel="log10(1 + duration hours)", ylabel="Outage records")
            chart("outage_duration_distribution", duration)
            def depots(ax):
                table = summarize_duration(o, "depot").dropna(subset=["depot"])
                top = table.nlargest(12, "outage_records").sort_values("outage_records")
                ax.barh(top.depot.astype(str), top.outage_records, color="#225A85")
                ax.set(title="Top depots by historical source outage records", xlabel="Source records")
            chart("outages_top_depots", depots)
            def estimate_distribution(ax):
                ax.bar(estimates.distinct_eligible_estimates, estimates.incident_ids, color="#225A85")
                ax.set(title="Distinct eligible recorded ETR values per incident (not revisions)",
                       xlabel="Distinct estimate timestamps", ylabel="Incident IDs")
                if (estimates.incident_ids > 0).any():
                    ax.set_yscale("log")
            chart("etr_distinct_estimates", estimate_distribution)

    (output / "READ_ME.txt").write_text(
        "Phase 1 EDA; read-only catalog, unmodified Parquet files.\n"
        "Records are not necessarily unique incidents. CI/CH are reported record sums; "
        "duplicates, nested events and repeated observations can inflate them.\n"
        "Duration uses restore minus begin, excluding missing/negative elapsed times "
        "and flagged exact duplicates. Zero durations are retained for review. "
        "Timestamp mismatches remain visible; confirm target definition before modelling.\n"
        "ETR values flagged missing, invalid, suspected placeholder, pre-2016 or "
        "post-2025 are excluded from eligible estimate counts, not removed from source.\n"
        "Distinct ETR timestamps are not actual revisions; issuance timestamps are absent.\n"
        "Retrospective ETR errors use only IDs unique in both tables, plausible ETR "
        "timestamps at/after begin, valid elapsed times and no duration discrepancy flag. "
        "Positive signed error means restoration occurred after the recorded estimate. "
        "These metrics do NOT establish initial/final ETR accuracy or population accuracy.\n"
        "Storm dates are unverified. No storm-outage or feeder join was attempted. "
        "Active-event restoration times are not treated as labels. "
        "Reported snapshots, projections and scenarios are not historical realized outcomes.\n"
        "All files are for authorized local use; keep confidential.\n",
        encoding="utf-8",
    )
    print(f"EDA reports: {output}")


if __name__ == "__main__":
    main()
