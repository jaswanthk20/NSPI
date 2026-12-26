"""Detailed historical outage patterns, duration and severity."""
from eda_common import *

def run(ctx):
    o=duration_data(ctx)
    for col in ["year","month","calendar_month","weekday","hour","season","territory","depot","cea","problem_cause","problem_device","ci_band"]:
        ctx.save("duration_by_"+col,duration_stats(o,col))
    for cols in [["year","season"],["year","territory"],["territory","ci_band"],["cea","ci_band"],["year","cea"]]:
        ctx.save("duration_by_"+"_".join(cols),duration_stats(o,cols))
    valid=o.loc[o.eligible].copy()
    bins=[-0.00001,0,1,3,6,12,24,48,72,168,720,np.inf]
    labels=["zero","0–1h","1–3h","3–6h","6–12h","12–24h","24–48h","48–72h","3–7d","7–30d",">30d"]
    valid["duration_band"]=pd.cut(valid.eda_hours,bins,labels=labels)
    band=valid.groupby("duration_band",observed=False).size().reset_index(name="records")
    band["pct_eligible"]=100*band.records/max(len(valid),1)
    ctx.save("duration_bands",band)
    # Quantiles compare timestamp and reported durations; no outcome correction.
    rows=[]
    for col in ["duration_hours","eda_hours","strict_hours","customer_interruptions","customer_hours"]:
        s=numeric(o[col]).dropna()
        rows.append({"measure":col,"n":len(s),"mean":s.mean(),"sd":s.std(),**{f"p{p}":s.quantile(p/100) for p in [0,25,50,75,90,95,99,100]}})
    ctx.save("numeric_distribution",pd.DataFrame(rows))
    # Descriptive association, NOT causality. Customer hours is an outcome.
    fields=["eda_hours","customer_interruptions","customer_hours","hour","calendar_month"]
    cor=valid[fields].apply(numeric).corr(method="spearman")
    ctx.save("spearman_descriptive",cor.rename_axis("variable").reset_index())
    m=duration_stats(o,"month").dropna(subset=["month"])
    m["month"]=pd.to_datetime(m.month)
    def trend(ax):
        ax.plot(m.month,m.median_hours,label="Median")
        ax.plot(m.month,m.p90_hours,label="P90")
        ax.set(title="Monthly restoration duration",ylabel="Hours"); ax.legend()
    ctx.plot("duration_monthly",trend)
    def bar(ax):
        ax.bar(band.duration_band.astype(str),band.records,color="#276A93")
        ax.tick_params(axis="x",rotation=40); ax.set(title="Eligible outage-duration distribution",ylabel="Records")
    ctx.plot("duration_bands",bar)
    ctx.notes("""Historical outage records, not unique customer outages. Counts and reported CI may include nested/duplicate events. Duration = restore minus begin; exact duplicates and invalid/negative elapsed times excluded from duration statistics, not source counts. Strict sensitivity also excludes duration mismatches. Zero duration retained. Customer hours is an outcome, not an initial predictor. No cause/device/CI availability at issuance is assumed. Group-level comparisons are descriptive and may be confounded by storm mix and sample size.""")
if __name__=="__main__": stage_cli("eda_02_historical",run)
