"""Feature readiness and descriptive associations; no model training."""
from eda_common import *

def run(ctx):
    o=duration_data(ctx)
    registry=[
       ("territory","candidate","Validate availability at first ETR and stable coding"),
       ("depot","candidate","Validate historical mapping and initial availability"),
       ("feeder","candidate","Validate historical mapping and unseen feeders"),
       ("feeder_section","candidate","Missingness and historical reference coverage"),
       ("source","candidate","Confirm operational meaning and availability"),
       ("begin_datetime","candidate","Known onset may differ from report/issuance time"),
       ("customer_interruptions","conditional","Confirm initial versus final customer count"),
       ("problem_cause","conditional","May be assessed too late for initial ETR"),
       ("problem_device","conditional","May be assessed too late for initial ETR"),
       ("cea","conditional","May be final classification, not storm indicator"),
       ("customer_hours","exclude","Outcome / potential target leakage"),
       ("duration_hours","target_only","Reported duration; compare timestamp-derived alternative"),
       ("restore_datetime","target_only","Actual restoration; never initial predictor"),
       ("incident_id","join_only","Nonunique; not a model feature"),
    ]
    rows=[]
    for col,status,note in registry:
        s=o[col]
        rows.append({"field":col,"availability_decision":status,"nonmissing_records":int(s.notna().sum()),"missing_pct":100*s.isna().mean(),"distinct_nonmissing":s.nunique(),"verification_needed":note})
    ctx.save("historical_feature_readiness",pd.DataFrame(rows))
    # Last calendar year is a proposed chronological holdout, not used to score a model.
    latest=o.year.max()
    o["proposed_split"]=np.where(o.year.eq(latest).fillna(False),"latest_year_holdout",np.where(o.year.isna(),"unknown_year","earlier_years"))
    ctx.save("proposed_temporal_split",duration_stats(o,["proposed_split","year"]))
    # Univariate median spread, with minimum sample threshold disclosed; no causal/ML importance.
    stats=[]
    base=o[o.proposed_split.eq("earlier_years") & o.strict_hours.notna()].copy()
    for field in ["territory","depot","feeder","source","season","hour","ci_band","problem_cause","problem_device","cea"]:
        t=base.groupby(field,dropna=False,observed=True).strict_hours.agg(["size","median"]).reset_index()
        use=t[t["size"]>=30]
        stats.append({"field":field,"development_records":len(base),"groups_total":len(t),"groups_with_30_or_more":len(use),
            "records_in_supported_groups":int(use["size"].sum()),"min_supported_group_median_hours":use["median"].min(),
            "max_supported_group_median_hours":use["median"].max(),"supported_median_spread_hours":use["median"].max()-use["median"].min()})
    ctx.save("univariate_descriptive_association",pd.DataFrame(stats))
    gaps=[
      ("ETR issuance/revision logs","requested; missing in current historical schema","Initial ETR error and actual revision counts cannot be established"),
      ("Verified storm dates and affected regions","unverified / not fully established","No certified storm-only training set"),
      ("Historical weather forecasts as issued","not established","No weather features known at initial ETR"),
      ("Historical observed weather","external/NSP enrichment pending","No measured weather covariates in historical outage table"),
      ("Crew availability and work times","planning snapshots only; historical detail unconfirmed","No learned crew productivity or feasible schedule"),
      ("Travel/access restrictions","historical coverage unconfirmed","No route or traffic effect estimation"),
      ("Nested dependencies/feeder topology","explicit relationships unavailable","Do not infer parent/child from repeated IDs"),
      ("Forecast cutoff and client KPIs","pending agreement","No final evaluation or revision policy"),
    ]
    ctx.save("data_gap_register",pd.DataFrame(gaps,columns=["item","current_evidence","modelling_consequence"]))
    ctx.notes("""This is a readiness review, not feature importance, data preparation for model training or a fitted model. Proposed chronological holdout is the latest year in the existing table, not a guarantee of storm/event independence; grouped outages/overlapping storm events need leakage checks when verified. Median spread among categories with >=30 strict eligible development records is descriptive, confounded and not comparable as causal importance. Candidate variables must be confirmed available at forecast issuance. Outcome variables must not enter an initial ETR model. No imputation, encoders, or train/test datasets are written.""")
if __name__=="__main__": stage_cli("eda_07_feature_readiness",run)
