
# Operational Snapshot Analysis

## 1. Objective

Investigate operational outage observations, reporting
timestamps, customer impact, crew assignments and
historical restoration outcome availability to support
dynamic ETR forecasting.

## 2. Dataset Summary

| Dataset | Records | Columns |
|---|---:|---:|
| Bronze Active Events | 5,141 | 20 |
| Bronze Infoview Export | 45 | 40 |
| Silver Active Events | 603 | 42 |
| Silver Infoview Export | 45 | 68 |

- Four operational snapshots.
- 648 incident observations.
- 4,538 formula-generated rows excluded from Silver.
- No duplicate incident identifiers within snapshots.

## 3. Timestamp Findings

| Snapshot | Inferred Reporting Time |
|---|---|
| December 4, 2025 - 1600 | Approximately 15:45 |
| December 4, 2025 - 1700 | Approximately 16:45 |
| January 18, 2026 workbook | January 19, 2026, 08:44 |
| Infoview Export | September 22, 2020, 21:43 |

- All 603 Active Event observations demonstrate an
  approximately one-hour duration discrepancy.
- Recorded Restore Time is constant within each
  Active Event snapshot.
- Recorded Restore Time must not be assumed to
  represent actual restoration.
- All inferred reporting times remain unverified.
- Infoview reporting time reconstruction methods
  differ by no more than four seconds.

## 4. Dynamic Incident Characteristics

30 incidents were observed in both December snapshots.

- 29 incidents increased in elapsed duration.
- One incident decreased in elapsed duration following
  a change in its recorded beginning timestamp.
- Four incidents increased in call count.
- Customer counts remained unchanged.
- Recorded customer hours remained unchanged.
- 15 incidents were no longer observed.
- Five incidents were newly observed.

Disappearance from a snapshot does not establish
that an incident was restored.

## 5. Customer Impact Findings

Rough CH = Reported Customer Count x Duration Hours

- Formula validated across all 603 observations.
- 542 observations contain zero CH but positive Rough CH.
- 600 observations contain CH below Rough CH.
- Rough CH is an operational impact proxy rather than
  verified accumulated customer hours.

## 6. Infoview Operational Attributes

- 45 incident observations.
- 18 observations contain crew information.
- 26 incidents are unassigned.
- 44 incidents have unknown device causes.
- Seven incidents contain operational notes.

Potential restoration factors identified from notes:

- Daylight restrictions.
- Specialized crew requirements.
- Difficult terrain and accessibility.
- Weather-related safety restrictions.

## 7. Historical Outcome Coverage

| Snapshot | Observations | Candidate Outcomes |
|---|---:|---:|
| December 1600 | 45 | 36 |
| December 1700 | 35 | 31 |
| January 2026 | 523 | 0 |
| Infoview 2020 | 45 | 33 |
| Total | 648 | 100 |

- 110 single historical record matches.
- 100 provisional outcome candidates.
- 74 distinct incidents with candidate outcomes.
- 26 repeated candidate observations.
- 548 unresolved observations.
- Overall candidate coverage: 15.43%.
- Coverage excluding January 2026: 80%.

## 8. Preliminary Infoview ETR Benchmark

| Metric | Result |
|---|---:|
| Eligible observations | 33 |
| Mean estimated remaining hours | 30.038 |
| Mean candidate actual remaining hours | 8.114 |
| Mean signed error (actual minus estimate) | -21.923 |
| Mean absolute error | 22.613 |
| Median absolute error | 21.933 |
| P90 absolute error | 41.807 |
| ETR attainment | 90.91% |

Existing estimates demonstrate substantial overestimation
within this selected sample.

High attainment does not necessarily indicate high
forecasting accuracy.

## 9. Additional Data Requirements

| ID | Required Data | Priority |
|---|---|---|
| DR-001 | 2026 actual restoration outcomes | Critical |
| DR-002 | Timestamped ETR revision history | Critical |
| DR-003 | Historical operational snapshots | Critical |
| DR-004 | Verified timestamp definitions and time zones | Critical |
| DR-005 | Crew assignment and dispatch history | High |
| DR-006 | Crew availability and working hours | High |
| DR-007 | Damage assessments and repair records | High |
| DR-008 | Travel times and accessibility restrictions | High |
| DR-009 | Operational customer count definitions | High |
| DR-010 | Incident reset and reopening history | High |

## 10. Limitations

- Historical outcome associations remain provisional.
- Reporting timestamps are inferred.
- Historical and operational incident definitions
  require reconciliation.
- The Infoview benchmark represents a single snapshot.
- Matched observations may not represent all outages.
- Repeated observations are not independent samples.
- Complete ETR revision histories are unavailable.
- Operational data is currently insufficient for
  reliable standalone dynamic model training.

## 11. Status

Preliminary operational data integration and
exploratory benchmarking completed.

Client validation and additional data acquisition
remain outstanding.
