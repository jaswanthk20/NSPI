
# Historical ETR Performance Analysis

## 1. Objective

Evaluate historical ETR performance, identify potential
forecasting drivers, and investigate the impact of major
storm events.

## 2. Dataset Summary

| Dataset | Records |
|---|---:|
| Historical outages | 155,545 |
| Historical ETR records (Silver) | 298,919 |
| Historical storm records | 200 |
| Candidate outage-storm associations | 63,935 |

## 3. Historical Baseline

- Unique outage incidents: 152,568
- Matched incident IDs: 149,492
- Candidate ETR coverage: 97.95%
- Eligible baseline incidents: 147,685
- ETR attainment: 96.56%
- Mean signed error: -10.293 hours
- Mean absolute error: 10.621 hours
- Median absolute error: 2.800 hours
- 90th percentile absolute error: 28.933 hours

Signed error is defined as actual restoration time
minus recorded ETR.

## 4. Key Findings

### Temporal Performance
- 2019 MAE: 17.50 hours
- 2022 MAE: 22.92 hours
- 2022 recorded the highest annual MAE.

### Outage Cause
- Adverse Weather MAE: 22.79 hours
- Tree Contacts MAE: 14.39 hours
- Loss of Supply MAE: 14.19 hours

### Geography
- Northeast MAE: 13.00 hours
- Cape Breton MAE: 11.56 hours
- Metro MAE: 9.01 hours
- West MAE: 8.98 hours

### Storm Association
- During weather MAE: 11.55 hours
- Post-weather MAE: 7.27 hours
- Unknown storm phase MAE: 42.77 hours
- Outside available windows MAE: 3.69 hours

## 5. Major Storm Contributions

| Metric | Fiona | Dorian |
|---|---:|---:|
| Eligible incidents | 8,982 | 9,110 |
| MAE (hours) | 54.44 | 33.12 |
| Attainment | 99.99% | 99.85% |
| Share of total absolute error | 31.18% | 19.24% |

Combined results:
- Incidents: 18,092
- Incident share: 12.25%
- Total absolute error share: 50.41%
- Combined MAE: 43.71 hours
- MAE excluding both groups: 6.00 hours

## 6. Implications for Forecasting

- Investigate storm-specific forecasting approaches.
- Balance ETR attainment against forecasting accuracy.
- Account for extreme weather conditions.
- Investigate geographic and outage-cause differences.
- Retain major storms for model development and evaluation.
- Evaluate forecasting performance on unseen storm events.

## 7. Limitations

- Initial and revised ETRs cannot currently be distinguished.
- ETR issuance timestamps are unavailable.
- Storm date corrections remain unverified.
- Temporal association does not establish causation.
- Some outages match multiple storm windows.
- Unmatched outages are not confirmed non-storm outages.
- Baseline uses only eligible one-to-one incident relationships.
- Customer-weighted accuracy has not been evaluated.
- ETR revision frequency cannot currently be evaluated.
- Feature availability at prediction time requires validation.

## 8. Status

Preliminary historical analysis completed.
Business validation and additional data integration pending.
