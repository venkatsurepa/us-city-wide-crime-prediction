# Experiment E3 — BLS unemployment mechanism test (§7.2 mechanism 1)
**Date:** 2026-05-29

**Verdict: DIRECTIONALLY_AGAINST_MECHANISM_UNDERPOWERED.**

Mechanism 1 NOT supported. The data point AGAINST mechanism 1's prediction: property mean r -0.246 is NEGATIVE (vs predicted positive), and 3 of 4 property bands show negative direction. Non-property control mean r +0.026. With n=12 cities individual p-values do not reach 0.05, so the test is power-limited; the directional pattern is the opposite of mechanism 1's prediction. Paper integration: §7.2 mechanism 1 downgraded to "tested with directional evidence AGAINST the mechanism — cohort sample size limits significance." Alternative mechanisms (2/3/4) and/or contemporaneous shocks (post-pandemic theft patterns) warrant more weight.

## D1 BLS LAUS data summary

- Source: BLS Public API v2 — series `LAUMT{state2}{cbsa5}0000003` (unemployment rate, not seasonally adjusted) per cohort MSA.
- Window: 2023-05..2026-04 (36 months).
- Rows in window: 422 (12 cities × 36 months).

## D2 Per-city unemployment trajectory features

| city | y1 mean | y2 mean | y3 mean | y2→y3 change | y3 slope |
|---|---|---|---|---|---|
| bos | 3.28 | 3.85 | 4.37 | +0.52 | +0.021 |
| chi | 4.64 | 5.07 | 4.75 | -0.32 | +0.096 |
| dal | 3.82 | 3.95 | 4.02 | +0.07 | +0.001 |
| dc | 2.69 | 3.27 | 4.09 | +0.81 | +0.053 |
| den | 3.51 | 4.21 | 3.91 | -0.30 | +0.004 |
| det | 3.77 | 4.92 | 5.02 | +0.10 | +0.009 |
| min | 2.69 | 3.17 | 4.06 | +0.89 | +0.135 |
| nyc | 4.33 | 4.49 | 4.91 | +0.42 | -0.012 |
| phi | 3.80 | 4.15 | 4.62 | +0.47 | -0.042 |
| san | 3.96 | 4.36 | 4.65 | +0.29 | -0.020 |
| sea | 4.26 | 4.32 | 5.04 | +0.72 | +0.100 |
| sfo | 3.88 | 4.26 | 4.42 | +0.16 | -0.040 |

## D3 Property-band vs non-property correlations

**Property bands (mechanism 1 prediction: y2_y3_change > 0 → calibration > 1; positive Pearson r expected):**

| band | feature | Pearson r | p | Spearman rho | p | n cities |
|---|---|---|---|---|---|---|
| burglary | y2_y3_change | -0.466 | 0.244 | -0.452 | 0.260 | 8 |
| burglary | y3_mean | +0.119 | 0.779 | +0.143 | 0.736 | 8 |
| burglary | y3_slope | +0.739 | 0.036 | +0.738 | 0.037 | 8 |
| motor_vehicle_theft | y2_y3_change | +0.124 | 0.716 | +0.173 | 0.612 | 11 |
| motor_vehicle_theft | y3_mean | +0.404 | 0.218 | +0.327 | 0.326 | 11 |
| motor_vehicle_theft | y3_slope | +0.141 | 0.680 | +0.155 | 0.650 | 11 |
| larceny_theft | y2_y3_change | -0.281 | 0.376 | -0.280 | 0.379 | 12 |
| larceny_theft | y3_mean | -0.244 | 0.444 | -0.357 | 0.255 | 12 |
| larceny_theft | y3_slope | -0.112 | 0.729 | -0.021 | 0.948 | 12 |
| property_destruction_vandalism | y2_y3_change | -0.360 | 0.307 | -0.309 | 0.385 | 10 |
| property_destruction_vandalism | y3_mean | -0.311 | 0.381 | -0.370 | 0.293 | 10 |
| property_destruction_vandalism | y3_slope | +0.462 | 0.179 | +0.576 | 0.082 | 10 |

**Non-property bands (control — should show weaker correlations):**

| band | feature | Pearson r | p | Spearman rho | p | n cities |
|---|---|---|---|---|---|---|
| aggravated_assault | y2_y3_change | +0.603 | 0.282 | +0.400 | 0.505 | 5 |
| aggravated_assault | y3_mean | +0.415 | 0.488 | +0.300 | 0.624 | 5 |
| aggravated_assault | y3_slope | -0.700 | 0.188 | -0.300 | 0.624 | 5 |
| simple_assault | y2_y3_change | -0.612 | 0.060 | -0.491 | 0.150 | 10 |
| simple_assault | y3_mean | -0.306 | 0.390 | -0.212 | 0.556 | 10 |
| simple_assault | y3_slope | -0.348 | 0.324 | -0.333 | 0.347 | 10 |
| drug_weapon_public_order | y2_y3_change | +0.086 | 0.839 | +0.143 | 0.736 | 8 |
| drug_weapon_public_order | y3_mean | -0.519 | 0.187 | -0.333 | 0.420 | 8 |
| drug_weapon_public_order | y3_slope | -0.313 | 0.451 | -0.357 | 0.385 | 8 |

**Property vs non-property mean Pearson r on y2_y3_change:** property -0.246, non-property +0.026; diff -0.271.

## D0 verification

23/24 re-derived values matched within 0.5% absolute. See `outputs/experiment_e3/verification_log.json`.

## File manifest (SHAs)

```
scripts/experiment_e3_bls_mechanism.py  6b07a7bbd9cb       19020 B
data/bls/laus_cohort_monthly.parquet  849aab573c66        6316 B
data/bls/per_city_unemployment_features.parquet  55a4c44baccc        6250 B
outputs/experiment_e3/property_unemployment_correlation.parquet  74cc37e637f1        6047 B
outputs/experiment_e3/verification_log.json  92d3125ef052        8917 B
outputs/experiment_e3_report.md  0f4a36662dc6        3872 B
```
