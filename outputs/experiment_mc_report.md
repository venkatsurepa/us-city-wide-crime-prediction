# Experiment MC — Multiple comparisons correction (BH-FDR)
**Date:** 2026-05-29

**Method:** Two-sided p-values from existing audit bias_slope and bias_se (normal approximation), then Benjamini-Hochberg FDR via statsmodels.stats.multitest.multipletests(method='fdr_bh') at q=0.05 and q=0.10. Each audit level is corrected INDEPENDENTLY (per-cell 340 tests, cohort-band 40 tests, per-axis-overall 5 tests).

**Overall verdict: ROBUST.**

§5.2 substantive findings (pct_hispanic + adi_natrank significant in same direction) **survive BH-FDR correction at q=0.05**. Paper integration: one sentence in §5.2 noting "results are robust to BH-FDR multiple comparisons correction at q=0.05."

## D1 Pre/post-correction survival summary

| audit level | n tests | uncorrected p<0.05 | uncorrected p<0.10 | BH-FDR q=0.05 survive | BH-FDR q=0.10 survive |
|---|---|---|---|---|---|
| per_axis_overall | 5 | 2 | 4 | 2 (40.0%) | 4 (80.0%) |
| cohort_band | 40 | 18 | 21 | 17 (42.5%) | 17 (42.5%) |
| per_cell | 340 | 102 | 133 | 70 (20.6%) | 87 (25.6%) |

## D2 Per-axis overall FDR table

| axis | slope | SE | uncorrected p | BH-adj p | q=0.05 survive | q=0.10 survive |
|---|---|---|---|---|---|---|
| pct_nh_black | -0.0155 | 0.0082 | 0.0600 | 0.0810 | ✗ | ✓ |
| pct_hispanic | -0.0509 | 0.0074 | 0.0000 | 0.0000 | ✓ | ✓ |
| pct_nh_asian | -0.0088 | 0.0077 | 0.2560 | 0.2560 | ✗ | ✗ |
| adi_natrank | -0.0481 | 0.0111 | 0.0000 | 0.0000 | ✓ | ✓ |
| median_hh_income | +0.0142 | 0.0077 | 0.0648 | 0.0810 | ✗ | ✓ |

## D2 §5.4 MV theft DC/DEN/SFO sub-cluster (per-cell)

Among the 9 of 15 (3 cities × 5 axes) per-cell tests for MV theft DC/DEN/SFO that have uncorrected p<0.05:
- Uncorrected p<0.05: 9 of 15
- BH-FDR q=0.05 survive: 8 of 15
- BH-FDR q=0.10 survive: 8 of 15

## Cohort-band BH-FDR survivors (q=0.05)

| band | axis | slope | uncorrected p | BH-adj p |
|---|---|---|---|---|
| aggravated_assault | median_hh_income | +0.0407 | 0.0052 | 0.0174 |
| burglary | pct_nh_black | -0.0312 | 0.0090 | 0.0241 |
| burglary | pct_hispanic | -0.0260 | 0.0177 | 0.0442 |
| burglary | adi_natrank | -0.0848 | 0.0000 | 0.0000 |
| burglary | median_hh_income | +0.0430 | 0.0001 | 0.0008 |
| larceny_theft | pct_hispanic | -0.1394 | 0.0001 | 0.0007 |
| larceny_theft | pct_nh_asian | -0.0983 | 0.0086 | 0.0241 |
| motor_vehicle_theft | pct_nh_black | -0.0574 | 0.0000 | 0.0001 |
| motor_vehicle_theft | pct_hispanic | -0.0951 | 0.0000 | 0.0000 |
| motor_vehicle_theft | pct_nh_asian | +0.0427 | 0.0004 | 0.0017 |
| motor_vehicle_theft | adi_natrank | -0.1156 | 0.0000 | 0.0000 |
| motor_vehicle_theft | median_hh_income | +0.0741 | 0.0000 | 0.0000 |
| property_destruction_vandalism | pct_hispanic | -0.0340 | 0.0088 | 0.0241 |
| property_destruction_vandalism | adi_natrank | -0.0696 | 0.0003 | 0.0017 |
| property_destruction_vandalism | median_hh_income | +0.0311 | 0.0199 | 0.0467 |
| robbery | pct_hispanic | -0.0368 | 0.0011 | 0.0046 |
| simple_assault | pct_hispanic | -0.0601 | 0.0021 | 0.0078 |

## D0 verification (re-derived from artifacts)

6/6 re-derived values matched within 0.5% absolute. See `outputs/experiment_mc/verification_log.json`.

## File manifest (SHAs)

```
scripts/experiment_mc_fdr.py  b76dc15bc391       13408 B
outputs/experiment_mc/per_cell_fdr.parquet  e2a67cd047d9       29503 B
outputs/experiment_mc/cohort_band_fdr.parquet  f663c68aef2e       11361 B
outputs/experiment_mc/per_axis_overall_fdr.parquet  df4579d7fd87        8503 B
outputs/experiment_mc/verification_log.json  d3ef5e01b485        1789 B
outputs/experiment_mc_report.md  (missing)
```
