"""Recorded ETR behaviour, linkage, missingness and retrospective errors."""
from eda_common import *

def errors(df, by):
    if isinstance(by,str): by=[by]
    return df.groupby(by,dropna=False,observed=True).agg(
        n=("signed_error_hours","count"),mean_signed_error_hours=("signed_error_hours","mean"),
        mae_hours=("abs_error_hours","mean"),median_abs_error_hours=("abs_error_hours","median"),
        p90_abs_error_hours=("abs_error_hours",lambda x:x.quantile(.9)),
        late_pct=("signed_error_hours",lambda x:100*x.gt(0).mean()),
        early_pct=("signed_error_hours",lambda x:100*x.lt(0).mean()),
        equal_pct=("signed_error_hours",lambda x:100*x.eq(0).mean()),
    ).reset_index()

def run(ctx):
    o=duration_data(ctx); e=etr_data(ctx)
    oc=o.dropna(subset=["incident_key"]).groupby("incident_key").size().rename("outage_rows")
    ec=e.dropna(subset=["incident_key"]).groupby("incident_key").agg(etr_rows=("etr_record_id","size"), eligible_rows=("eligible_etr_datetime","count"), distinct_estimates=("eligible_etr_datetime","nunique"))
    keys=oc.to_frame().join(ec,how="outer").fillna(0).astype(int)
    keys["link_status"]=np.select([keys.outage_rows.eq(0),keys.etr_rows.eq(0),keys.outage_rows.eq(1)&keys.etr_rows.eq(1)],["etr_only","outage_only","one_to_one"],default="nonunique_match")
    keys["estimate_status"]=np.select([keys.etr_rows.eq(0),keys.eligible_rows.eq(0),keys.distinct_estimates.eq(1)],["no_linked_etr","no_eligible_etr","one_distinct_eligible"],default="multiple_distinct_eligible")
    ctx.save("link_and_estimate_status",keys.groupby(["link_status","estimate_status"],observed=True).agg(incident_ids=("outage_rows","size"),outage_rows=("outage_rows","sum"),etr_rows=("etr_rows","sum")).reset_index())
    # Every outage source record is kept for missingness analysis; many-to-many avoided.
    status=o.merge(keys[["estimate_status"]],left_on="incident_key",right_index=True,how="left",validate="many_to_one")
    status["duration_class"]=np.select([status.eda_hours.isna(),status.eda_hours.eq(0),status.eda_hours.le(1/60),status.eda_hours.le(1)],["ineligible","zero","0–1 minute","1–60 minutes"],default=">1 hour")
    ctx.save("etr_availability_by_duration",status.groupby(["duration_class","estimate_status"],dropna=False).agg(outage_records=("outage_record_id","size"),distinct_incidents=("incident_key","nunique")).reset_index())
    ctx.save("etr_availability_by_year",status.groupby(["year","estimate_status"],dropna=False).size().reset_index(name="outage_records"))
    one=keys.index[keys.link_status.eq("one_to_one")]
    match=o[o.incident_key.isin(one)].merge(e.loc[e.incident_key.isin(one),["incident_key","eligible_etr","etr_datetime"]],on="incident_key",validate="one_to_one")
    match["plausible"]=match.eligible_etr & match.etr_datetime.ge(match.begin_datetime)
    broad=match[match.plausible & match.eda_hours.notna()].copy()
    strict=match[match.plausible & match.strict_hours.notna()].copy()
    def add_error(f):
        f["signed_error_hours"]=(f.restore_datetime-f.etr_datetime).dt.total_seconds()/3600
        f["abs_error_hours"]=f.signed_error_hours.abs()
        return f
    broad=add_error(broad); strict=add_error(strict)
    cohorts=pd.concat([broad.assign(cohort="timestamp_eligible"),strict.assign(cohort="strict_no_mismatch")],ignore_index=True)
    ctx.save("error_sensitivity",errors(cohorts,"cohort"))
    for col in ["year","territory","depot","cea","ci_band","season"]:
        ctx.save("strict_error_by_"+col,errors(strict,col))
    tolerances=[]
    for h in (1,2,4,6,12,24,48):
        tolerances.append({"tolerance_hours":h,"cohort_n":len(strict),"within_tolerance_n":int(strict.abs_error_hours.le(h).sum()),"within_tolerance_pct":100*strict.abs_error_hours.le(h).mean()})
    ctx.save("strict_tolerance_sensitivity",pd.DataFrame(tolerances))
    ctx.save("cohort_waterfall",pd.DataFrame([{"step":"one_to_one","records":len(match)},{"step":"plausible_etr","records":int(match.plausible.sum())},{"step":"valid_elapsed","records":len(broad)},{"step":"no_duration_mismatch","records":len(strict)}]))
    yr=errors(strict,"year")
    def plot(ax):
        ax.plot(yr.year.astype(float),yr.mae_hours,marker="o",label="MAE")
        ax.plot(yr.year.astype(float),yr.mean_signed_error_hours,marker="o",label="Signed error")
        ax.axhline(0,color="gray"); ax.set(title="Recorded ETR error by year",ylabel="Hours"); ax.legend()
    ctx.plot("recorded_etr_error_year",plot)
    ctx.notes("""ETR timestamp minus actual is NOT used; signed error = actual restoration minus recorded ETR (positive = late). Error cohort is restricted to unique IDs in both tables and plausible eligible timestamps. Not initial/final ETR accuracy, not a revision count, and not population accuracy. Tolerances are exploratory, not client-approved. Momentary outages may legitimately have no ETR; duration bands do not establish the business classification. No attempt to infer issuance order from row order or estimated restoration timestamps.""")
if __name__=="__main__": stage_cli("eda_03_etr",run)
