Phase 1 EDA; read-only catalog, unmodified Parquet files.
Records are not necessarily unique incidents. CI/CH are reported record sums; duplicates, nested events and repeated observations can inflate them.
Duration uses restore minus begin, excluding missing/negative elapsed times and flagged exact duplicates. Zero durations are retained for review. Timestamp mismatches remain visible; confirm target definition before modelling.
ETR values flagged missing, invalid, suspected placeholder, pre-2016 or post-2025 are excluded from eligible estimate counts, not removed from source.
Distinct ETR timestamps are not actual revisions; issuance timestamps are absent.
Retrospective ETR errors use only IDs unique in both tables, plausible ETR timestamps at/after begin, valid elapsed times and no duration discrepancy flag. Positive signed error means restoration occurred after the recorded estimate. These metrics do NOT establish initial/final ETR accuracy or population accuracy.
Storm dates are unverified. No storm-outage or feeder join was attempted. Active-event restoration times are not treated as labels. Reported snapshots, projections and scenarios are not historical realized outcomes.
All files are for authorized local use; keep confidential.
