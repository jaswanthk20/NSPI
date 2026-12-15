
# Historical Data Discovery

## Findings

- Outages: 155,545 records.
- Incident and ETR: 298,920 records.
- Matched incident IDs: 149,492.
- Outage match rate: 97.98%.
- ETR match rate: 50.02%.
- Exact duplicate outage rows: 3.
- Many-to-many incident relationships: 21.

## Table Grain

### tbl_outages
- Grain: Individual outage record within an incident.
- Primary key: outage_record_id (generated).
- Relationship key: incident_id.

### tbl_incident_etr
- Grain: Individual recorded ETR entry.
- Primary key: etr_record_id (generated).
- Relationship key: incident_id.

## Questions for NSPI

- DQ-001: What does each outage record represent?
- DQ-002: Why are 3,076 outage IDs unmatched?
- DQ-003: Why are 149,398 ETR IDs unmatched?
- DQ-004: Can CI and CH be summed across feeders
  without double-counting customers?
- DQ-005: What do multiple ETR records for an
  incident represent?
- DQ-006: Does ETR represent the initial, final
  or intermediate estimate?
- DQ-007: Is timestamped ETR revision history available?
- DQ-008: Are the three identical outage rows
  genuine duplicates?

## Design Decisions

- Preserve all records in Bronze.
- Keep outages and ETR records separate.
- Preserve source file, sheet and row lineage.
- Do not aggregate CI or CH until validated.
- Do not assume multiple ETR records are revisions.
- Table grain is provisional until confirmed by NSPI.
