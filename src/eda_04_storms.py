"""Storm-list audit and provisional time-window linkage; not verified attribution."""
from eda_common import *

def run(ctx):
    o=duration_data(ctx); s=ctx.read("historical.storm_events")
    for c in ["year","weather_type_1","weather_type_2","weather_type_3","event_day","esrp_level","timeline_verification_status","start_date_review_status","end_date_review_status","restoration_date_review_status"]:
        ctx.save("storm_records_by_"+c,s.groupby(c,dropna=False).size().reset_index(name="storm_list_records"))
    # A time match is a candidate, not proof of geography or cause.
    # Compare two date representations, never silently overwrite original dates.
    results=[]; audit=[]; membership={}
    for name,start,end in [("recorded","storm_start_datetime","storm_end_datetime"),("proposed","proposed_start_datetime","proposed_end_datetime")]:
        a=dates(s[start]); b=dates(s[end])
        valid=a.notna() & b.notna() & b.ge(a)
        hits=np.zeros(len(o),dtype=int)
        for i in range(len(s)):
            n=0; median=np.nan; p90=np.nan
            if valid.iloc[i]:
                mask=o.begin_datetime.ge(a.iloc[i]) & o.begin_datetime.le(b.iloc[i])
                hits+=mask.to_numpy(dtype=int)
                sub=o.loc[mask]
                n=len(sub); median=sub.eda_hours.median(); p90=sub.eda_hours.quantile(.9)
            results.append({"date_representation":name,"storm_id":s.storm_id.iloc[i],"storm_record_id":s.storm_record_id.iloc[i],
                "valid_ordered_window":bool(valid.iloc[i]),"candidate_outage_records":n if valid.iloc[i] else pd.NA,
                "candidate_median_hours":median,"candidate_p90_hours":p90})
        status=np.select([o.begin_datetime.isna(),hits==0,hits==1],["unknown_begin","outside_valid_windows","one_candidate_window"],default="overlapping_candidate_windows")
        membership[name]=status
        temp=o.assign(candidate_status=status)
        d=duration_stats(temp,"candidate_status")
        d.insert(0,"date_representation",name); audit.append(d)
    ctx.save("candidate_storm_window_counts",pd.DataFrame(results))
    ctx.save("candidate_window_duration_summary",pd.concat(audit,ignore_index=True))
    ctx.save("candidate_assignment_sensitivity",pd.DataFrame(membership).value_counts(dropna=False).reset_index(name="outage_records"))
    st=pd.DataFrame(results)
    q=st[st.valid_ordered_window].groupby("date_representation").candidate_outage_records.agg(["count","median","max"]).reset_index()
    ctx.save("window_count_summary",q)
    a=pd.concat(audit,ignore_index=True)
    def plot(ax):
        p=a.pivot(index="candidate_status",columns="date_representation",values="source_records").fillna(0)
        p.plot.bar(ax=ax);ax.set(title="Provisional temporal candidate coverage",ylabel="Outage source records");ax.tick_params(axis="x",rotation=20)
    ctx.plot("candidate_coverage",plot)
    ctx.notes("""All storm list dates are retained as supplied or proposed, not certified. Candidate linkage uses inclusive storm start/end windows and outage onset only, without geography or network causality. Overlap is explicitly counted; candidate counts per storm can double count. Outside a recorded window is NOT blue-sky classification; incomplete windows and non-weather events remain. Do not train or report storm-only KPIs using these labels before NS Power verification. Actual/forecast weather archives are still needed for feature engineering.""")
if __name__=="__main__": stage_cli("eda_04_storms",run)
