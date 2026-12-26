"""Shared local, read-only helpers for NSPI EDA stages 02–07."""
from pathlib import Path
from datetime import datetime
import argparse
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parents[1]

class Context:
    def __init__(self, con, output, charts=True):
        self.con = con
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.plt = None
        if charts:
            try:
                import matplotlib
                matplotlib.use("Agg")
                import matplotlib.pyplot as plt
                self.plt = plt
            except ImportError:
                print("matplotlib unavailable; CSVs only.")
    def read(self, table, fields=None):
        # All table/column names are constants from the scripts, not user input.
        select = "*" if fields is None else ", ".join('"' + c + '"' for c in fields)
        return self.con.execute(f"SELECT {select} FROM {table}").df()
    def save(self, name, df):
        df.to_csv(self.output / (name + ".csv"), index=False)
    def notes(self, text):
        (self.output / "READ_ME.txt").write_text(text.strip() + "\n", encoding="utf-8")
    def plot(self, name, draw):
        if self.plt is None:
            return
        fig, ax = self.plt.subplots(figsize=(10,5))
        try:
            draw(ax)
            fig.tight_layout()
            fig.savefig(self.output / (name + ".png"), dpi=160)
        finally:
            self.plt.close(fig)

def numeric(s):
    return pd.to_numeric(s, errors="coerce").astype(float)

def dates(s):
    return pd.to_datetime(s, errors="coerce")

def flag(s, unknown=True):
    return s.astype("boolean").fillna(unknown).astype(bool)

def incident_key(s):
    return s.astype("string").str.strip().replace("",pd.NA)

def duration_data(ctx):
    o=ctx.read("historical.outages")
    o["incident_key"]=incident_key(o.incident_id)
    o["begin_datetime"]=dates(o.begin_datetime)
    o["restore_datetime"]=dates(o.restore_datetime)
    elapsed=(o.restore_datetime-o.begin_datetime).dt.total_seconds()/3600
    o["elapsed_hours"]=elapsed
    o["eligible"]=elapsed.notna() & elapsed.ge(0) & ~flag(o.exact_duplicate_flag)
    o["eda_hours"]=elapsed.where(o.eligible)
    o["strict_hours"]=elapsed.where(o.eligible & ~flag(o.duration_mismatch_flag))
    o["year"]=o.begin_datetime.dt.year.astype("Int64")
    o["month"]=o.begin_datetime.dt.strftime("%Y-%m")
    o["calendar_month"]=o.begin_datetime.dt.month.astype("Int64")
    o["hour"]=o.begin_datetime.dt.hour.astype("Int64")
    o["weekday"]=o.begin_datetime.dt.day_name()
    o["season"]=o.calendar_month.map({12:"Winter",1:"Winter",2:"Winter",3:"Spring",4:"Spring",5:"Spring",6:"Summer",7:"Summer",8:"Summer",9:"Fall",10:"Fall",11:"Fall"})
    o["ci_band"]=pd.cut(numeric(o.customer_interruptions),[-0.1,0,10,50,100,500,1000,np.inf],labels=["0","1–10","11–50","51–100","101–500","501–1000",">1000"]).astype("string")
    return o

def etr_data(ctx):
    e=ctx.read("historical.incident_etr")
    e["incident_key"]=incident_key(e.incident_id)
    e["etr_datetime"]=dates(e.etr_datetime)
    e["eligible_etr"]=e.etr_datetime.notna()
    for col in ("etr_missing_flag","etr_invalid_flag","etr_before_2016_flag","etr_after_2025_flag","etr_placeholder_suspected_flag"):
        e["eligible_etr"] &= ~flag(e[col])
    e["eligible_etr_datetime"]=e.etr_datetime.where(e.eligible_etr)
    return e

def duration_stats(df, groups):
    if isinstance(groups,str): groups=[groups]
    return df.groupby(groups,dropna=False,observed=True).agg(
        source_records=("outage_record_id","size"),
        distinct_incidents=("incident_key","nunique"),
        eligible_records=("eda_hours","count"),
        strict_records=("strict_hours","count"),
        median_hours=("eda_hours","median"),
        mean_hours=("eda_hours","mean"),
        p90_hours=("eda_hours",lambda x:x.quantile(.9)),
        p95_hours=("eda_hours",lambda x:x.quantile(.95)),
        strict_median_hours=("strict_hours","median"),
        strict_p90_hours=("strict_hours",lambda x:x.quantile(.9)),
        reported_ci_sum=("customer_interruptions",lambda x:x.sum(min_count=1)),
    ).reset_index()

def groups_summary(df, groups, metrics):
    """Group-level reported values only; no summing across incompatible scopes."""
    if isinstance(groups,str): groups=[groups]
    specs={"source_rows":(metrics[0],"size")}
    for c in metrics:
        specs[c+"_nonmissing"]=(c,"count")
        specs[c+"_median"]=(c,"median")
        specs[c+"_min"]=(c,"min")
        specs[c+"_max"]=(c,"max")
        specs[c+"_reported_sum"]=(c,lambda s:s.sum(min_count=1))
    return df.groupby(groups,dropna=False,observed=True).agg(**specs).reset_index()

def stage_cli(name, run):
    parser=argparse.ArgumentParser(description=name)
    parser.add_argument("--output",type=Path,help="New output directory (must not exist).")
    parser.add_argument("--no-charts",action="store_true")
    args=parser.parse_args()
    import duckdb
    from create_database import DATABASE
    if not DATABASE.is_file():
        raise SystemExit("Database missing. Run python src/create_database.py")
    dest=args.output or ROOT/"reports"/"eda"/datetime.now().strftime("%Y%m%d_%H%M%S_%f")/name
    with duckdb.connect(str(DATABASE),read_only=True) as con:
        run(Context(con,dest,not args.no_charts))
    print(f"{name}: reports saved to {dest}")
