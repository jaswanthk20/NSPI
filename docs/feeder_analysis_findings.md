
# Feeder Network and ETR Performance Analysis

## 1. Objective

Establish relationships between historical outages and
feeder network identifiers, and investigate differences
in ETR performance across network classifications.

## 2. Dataset Summary

| Dataset | Records | Columns |
|---|---:|---:|
| Bronze feeder matrix | 1,822 | 12 |
| Silver feeder snapshots | 1,822 | 26 |
| Feeder dimension | 480 | 12 |
| Outage-feeder bridge | 155,545 | 13 |

## 3. Network Relationship Findings

- Four feeder matrix snapshots available.
- December 4 snapshots have identical matrix contents.
- 492 distinct network codes across all snapshots.
- 10 combined network identifiers identified.
- 2 identifiers contain repeated hyphens.
- 467 reference network candidates.
- 13 strategy-only network candidates.
- Historical source matching coverage: 99.64%.
- Matched outage records: 154,987.
- Unmatched outage records: 558.
- Conflicting matched identifiers: 866.
- Alternative-only matches: 348.

## 4. Feeder Performance Analysis

- Eligible incidents: 146,422.
- Excluded incidents: 1,263.
- Network identifiers analyzed: 412.
- Networks with at least 100 incidents: 297.

| Classification | Incidents | MAE (hours) |
|---|---:|---:|
| Rural | 100,669 | 11.19 |
| Suburban | 36,117 | 9.55 |
| City Centre | 3,536 | 9.38 |
| Urban | 5,618 | 8.36 |
| Underground | 482 | 5.40 |

## 5. Storm and Network Classification Interaction

| Classification | Outside Window MAE | Weather Window MAE | Multiplier |
|---|---:|---:|---:|
| Urban | 2.18 | 11.84 | 5.43 |
| Underground | 2.44 | 11.80 | 4.84 |
| Suburban | 3.05 | 11.44 | 3.74 |
| Rural | 3.93 | 11.65 | 2.96 |
| City Centre | 5.27 | 9.65 | 1.83 |

All network classifications demonstrate higher MAE
during proposed weather windows.

Rural networks account for the largest share of
incidents and total absolute error in the feeder analysis.

Urban networks experience the highest relative
increase in MAE during proposed weather windows.

## 6. Potential Modeling Implications

- Investigate network classification as a predictor.
- Investigate weather-network interaction effects.
- Account for geographic and operational differences.
- Evaluate feeder-specific historical performance.
- Investigate extreme forecasting errors.
- Explore differences in crew accessibility and travel.
- Validate feature importance through model evaluation.

## 7. Limitations

- Historical feeder configurations are unavailable.
- Recent classifications are provisional historical proxies.
- Source and feeder business definitions require validation.
- January 19 customer count definitions remain unverified.
- Storm timelines and associations remain unverified.
- Underground networks have relatively small sample sizes.
- Observed relationships do not establish causation.
- Future snapshot attributes must not introduce data leakage.

## 8. Status

Preliminary feeder analysis completed.
Client validation and operational data integration pending.
