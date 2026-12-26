"""EDA of reported restoration projections, strategy configurations and storm scenarios."""
from eda_common import *

def run(ctx):
    # Group by row scope/profile and day; never pool subtotal with detail.
    reports=[
        ("restoration.projection_setup",["snapshot_id"],["daily_start_hour","daily_end_hour","hours_per_event"]),
        ("restoration.projection_crew_totals",["snapshot_id","region","row_scope","projection_day"],["crews"]),
        ("restoration.events_by_etr_profile",["snapshot_id","etr_profile","region","network_type","customer_band"],["events","ci","chi","average_event_duration_hours","average_customer_duration_hours"]),
        ("restoration.restoration_projection_inputs",["snapshot_id","etr_profile","region","customer_band"],["initial_crews","events","ci","nested_events","projected_events"]),
        ("restoration.restoration_daily_projections",["snapshot_id","etr_profile","region","customer_band","projection_day"],["crews","events_at_start","hours","crew_hours_available","crew_hours_required","crew_hours_remaining","events_remaining"]),
        ("restoration.projection_reported_totals",["snapshot_id","row_scope"],["events","ci"]),
        ("restoration.projection_depot_allocations",["snapshot_id","region_raw","depot"],["internal","external"]),
        ("restoration.projection_regional_allocations",["snapshot_id","region_raw","row_scope"],["internal","external"]),
        ("etr_strategy.etr_strategy_revisions",["revision_number","etr_type","implementation_verification_status"],["elapsed_hours"]),
        ("etr_strategy.etr_profile_inputs",["etr_profile","count_revision_status"],["customers_out","predicted_events","crews","crew_hours","event_count","customer_count"]),
    ]
    for table,group,metrics in reports:
        f=ctx.read(table,group+metrics)
        for c in metrics:f[c]=numeric(f[c])
        q=groups_summary(f,group,metrics)
        # Sums of rates, duration assumptions, staffing across versions and daily
        # stock variables have no general interpretation. Omit all generic sums.
        q=q.drop(columns=[c for c in q if c.endswith("_reported_sum")])
        ctx.save(table.split(".")[-1]+"_profile",q)
    mat=ctx.read("etr_strategy.etr_matrix",["region_class","priority","etr_reference_error_flag","usable_etr_flag"])
    ctx.save("etr_matrix_quality",mat.groupby(["region_class","priority"],dropna=False).agg(records=("priority","size"),reference_errors=("etr_reference_error_flag","sum"),usable_values=("usable_etr_flag","sum")).reset_index())
    daily=ctx.read("restoration.restoration_daily_projections",["snapshot_id","etr_profile","region","customer_band","projection_day","crew_hours_available","crew_hours_required","events_remaining"])
    daily["capacity_gap_hours"]=numeric(daily.crew_hours_available)-numeric(daily.crew_hours_required)
    daily["projected_shortfall"]=daily.capacity_gap_hours.lt(0)
    ctx.save("projection_capacity_gap",daily.groupby(["snapshot_id","projection_day","region"],dropna=False).agg(planning_rows=("projected_shortfall","size"),comparable_rows=("capacity_gap_hours","count"),rows_with_shortfall=("projected_shortfall","sum"),median_gap_hours=("capacity_gap_hours","median"),median_events_remaining=("events_remaining","median")).reset_index())
    meta=ctx.read("storm_scenarios.storm_scenario_metadata",["scenario_id","storm_id","scenario_name_from_filename","report_datetime_verification_status"])
    if meta.scenario_id.duplicated().any(): raise ValueError("Scenario metadata IDs not unique; review before linking.")
    w=ctx.read("storm_scenarios.storm_scenario_weather",["scenario_id","weather_region","wind_speed_band_kmh","wind_direction","weather_type_1","severity_1_raw","weather_type_2","severity_2_raw","ground_condition_raw","foliage_season_raw"])
    ctx.save("scenario_weather_inputs",w.merge(meta,on="scenario_id",how="left",validate="many_to_one"))
    metrics=["estimated_customers_out","estimated_plt_person_hours","estimated_vegetation_person_hours","estimated_transmission_person_hours","estimated_feeders_off","estimated_branch_lines_off","estimated_services","estimated_conductor_spans","estimated_transformers","estimated_poles","estimated_trees_on_spans","estimated_transmission_structures"]
    for table,scope in [("storm_scenario_regional_impact","region"),("storm_scenario_depot_impact","depot_code"),("storm_scenario_reported_totals","total_label")]:
        df=ctx.read("storm_scenarios."+table,["scenario_id",scope]+metrics)
        # Only compare like-for-like unique scopes, no automatic summing or baseline selection.
        count=df.groupby(["scenario_id",scope],dropna=False).size().reset_index(name="records")
        ctx.save(table+"_grain_check",count)
        good=df.loc[~df.duplicated(["scenario_id",scope],keep=False)].merge(meta,on="scenario_id",how="left",validate="many_to_one")
        ctx.save(table+"_comparison",good)
        long=good.melt(id_vars=["storm_id","scenario_id",scope],value_vars=metrics,var_name="metric",value_name="estimate")
        if len(long):
            q=long.groupby(["storm_id",scope,"metric"],dropna=False).estimate.agg(["count","min","max"]).reset_index()
            q["range"]=q["max"]-q["min"]
            q["range_pct_of_min"]=100*q["range"]/q["min"].where(q["min"].gt(0))
            ctx.save(table+"_scenario_range",q)
    ctx.notes("""Reported projections/configuration/scenario estimates only. None is actual realized impact or a historical training label. Strategy revisions are workbook configuration versions, NOT customer ETR communications. Separate snapshots, scopes and days; do not sum repeated stock or subtotal rows. Capacity gap is a row-level reported arithmetic diagnostic, not modelled feasible capacity. Scenario ranges compare unique like-for-like scopes for the same storm; they do not prove the effect of changing one weather band, select an authoritative scenario, or reconstruct formulas. Missing/all-null fields remain missing.""")
if __name__=="__main__": stage_cli("eda_06_planning",run)
