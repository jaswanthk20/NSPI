"""Operational snapshot and reference network EDA. No actual duration inferred."""
from eda_common import *

def run(ctx):
    a=ctx.read("operational.active_events")
    # Dummy restore time is deliberately not used as actual restoration.
    a["ticket_delay_hours"]=(dates(a.create_datetime)-dates(a.begin_datetime)).dt.total_seconds()/3600
    a["ch_is_zero_positive_rough"]=flag(a.zero_ch_positive_rough_ch_flag,False)
    a["snapshot_reported_ci"]=numeric(a.reported_customer_count)
    a["rough_ch_proxy"]=numeric(a.rough_customer_hours)
    for groups in [["snapshot_id"],["snapshot_id","depot"],["snapshot_id","region"],["snapshot_id","network_type"],["snapshot_id","customer_size_band"]]:
        ctx.save("active_by_"+"_".join(groups),a.groupby(groups,dropna=False,observed=True).agg(
            records=("active_event_record_id","size"),distinct_incidents=("incident_id","nunique"),
            reported_customers_sum=("snapshot_reported_ci",lambda s:s.sum(min_count=1)),
            reported_rough_ch_sum=("rough_ch_proxy",lambda s:s.sum(min_count=1)),
            median_reported_elapsed_hours=("duration_hours","median"),
            median_ticket_delay_hours=("ticket_delay_hours","median"),
            negative_ticket_delays=("ticket_delay_hours",lambda s:s.lt(0).sum()),
            zero_ch_positive_rough_records=("ch_is_zero_positive_rough","sum")).reset_index())
    # Repeated incident/feeder observations are not proof of nesting.
    rep=a.groupby(["snapshot_id","feeder"],dropna=False).size().reset_index(name="records_on_feeder")
    ctx.save("active_feeder_multiplicity",rep.groupby(["snapshot_id","records_on_feeder"],dropna=False).size().reset_index(name="feeder_groups"))
    i=ctx.read("operational.infoview_export",["snapshot_id","region","depot","outage_status","crew_present_flag","original_customers","current_customers","remaining_time_hours","duration_hours","device_cause_unknown_flag"])
    for groups in [["snapshot_id"],["snapshot_id","region"],["snapshot_id","outage_status"]]:
        ctx.save("infoview_by_"+"_".join(groups),i.groupby(groups,dropna=False,observed=True).agg(
            records=("region","size"),crew_present=("crew_present_flag","sum"),unknown_device_cause=("device_cause_unknown_flag","sum"),
            median_reported_remaining_hours=("remaining_time_hours","median"),median_reported_elapsed_hours=("duration_hours","median"),
            reported_current_customers_sum=("current_customers",lambda s:s.sum(min_count=1))).reset_index())
    f=ctx.read("network.feeder_snapshots")
    ctx.save("feeder_snapshot_inventory",f.groupby(["snapshot_id","snapshot_date","snapshot_type"],dropna=False).agg(
        source_records=("feeder_snapshot_id","size"),network_codes=("network_code","nunique"),depots=("depot","nunique"),missing_customers=("customers",lambda s:s.isna().sum())).reset_index())
    ctx.save("feeder_class_counts",f.groupby(["snapshot_id","region","etr_classification","feeder_class"],dropna=False).size().reset_index(name="source_records"))
    # Exact normalized code audit within each reference snapshot, not historical assignment.
    code=lambda s:s.astype("string").str.strip().str.upper().replace("",pd.NA)
    f["key"]=code(f.network_code)
    a["key"]=code(a.feeder)
    out=[]
    for name,ref in f.groupby("snapshot_id",dropna=False):
        r=ref.dropna(subset=["key"]).groupby("key").agg(n=("feeder_snapshot_id","size"),depots=("depot","nunique"),reference_depot=("depot","first"))
        z=a.merge(r,left_on="key",right_index=True,how="left",validate="many_to_one")
        z["match_status"]=np.select([z.n.isna(),z.depots.gt(1).fillna(False),(z.n.gt(1)).fillna(False)],["unmatched","multiple_reference_depots","repeat_reference_same_or_unknown_depot"],default="single_reference_row")
        z["depot_comparison"]=np.select([z.n.isna(),z.depots.ne(1).fillna(True),z.depot.isna(),z.reference_depot.isna(),code(z.depot).eq(code(z.reference_depot)).fillna(False)],["no_match","ambiguous_or_missing_reference","missing_active_depot","missing_reference_depot","agrees"],default="differs")
        q=z.groupby(["snapshot_id","match_status","depot_comparison"],dropna=False).size().reset_index(name="active_source_records")
        q["reference_snapshot_id"]=name;out.append(q)
    if out:ctx.save("feeder_reference_match_audit",pd.concat(out,ignore_index=True))
    ctx.notes("""Snapshot-level observations are not unique outages across snapshots. Reported customer sums may overlap for nested events; Rough CH is a proxy per client clarification. Active recorded restore time is dummy; reported duration is elapsed/snapshot data, not final repair time. Negative ticket delays are flagged for review. Feeder reference matching is a diagnostic using each snapshot independently, NOT an as-of mapping or an inferred topology. No address, notes, incident identifiers or crew names exported.""")
if __name__=="__main__": stage_cli("eda_05_operations",run)
