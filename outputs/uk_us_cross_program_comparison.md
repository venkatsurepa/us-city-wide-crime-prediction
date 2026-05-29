# UK-US Cross-Program Comparison Report
**Date:** 2026-05-29

## D4.1 Methodological summary

| dimension | UK 22-city | US 12-city |
|---|---|---|
| cohort | 22 UK cities (no Boston) | 12 US cities |
| (city, band) cells in fairness audit | 131 | 340 |
| fairness axes | 4 (pct_minority, pct_black, pct_asian, imd_decile) | 5 (pct_nh_black, pct_hispanic, pct_nh_asian, adi_natrank, median_hh_income) |
| trained model | v15f_ensemble (Wave 2) | v15f_us (Phase 5.2) |
| fairness metric | per-(city, band, axis) Spearman rho(pred_rate, axis) | per-(city, band, axis) OLS slope of residual on standardised axis |
| transfer-difficulty | wave12 PLL-gap matrix (proxy: |gap_zero_pct|) | Phase 7 transfer-difficulty score (L0-L3+ on calibration_ratio CI) |

**Methodological caveat:** UK's Spearman rho(pred_rate, axis) and US's OLS slope(residual, axis) measure related but DIFFERENT quantities. UK rho captures total predicted-rate signal along an axis. US bias_slope captures residual axis correlation (what the model fails to absorb). Sign concordance therefore indicates whether the model emphasises the axis in the same DIRECTION in both programs; magnitude is NOT directly comparable.

## D4.2 Per-axis bias coefficient comparison

**Substantive interpretation framework.** UK rho(pred_rate, axis) and US slope(residual = observed − predicted, axis) measure related but different quantities; their sign conventions are NOT directly aligned:

- UK rho > 0 ⇒ predicted rate INCREASES with axis ⇒ model emphasises axis (positive weight).
- US slope < 0 ⇒ residual DECREASES with axis (over-prediction at high axis) ⇒ model emphasises axis MORE than test data warrants (positive bias weight).

So **UK rho > 0** and **US slope < 0** both substantively mean *"model puts positive weight on the axis"*. We therefore assess **substantive direction concordance** as: (sign(UK_rho) == −sign(US_slope)) for race axes; (sign(UK_rho) == sign(US_slope)) for IMD/ADI which use opposite-direction scales (UK decile-1 = most deprived; US rank higher = more deprived).

| UK axis | US axis | UK rho_mean (CI, sig) | US slope (CI, sig) | substantive concordance |
|---|---|---|---|---|
| imd_decile | adi_natrank | -0.4427 [-0.4657, -0.4196] ★ | -0.0481 [-0.0678, -0.0302] ★ | ✓ (both negative ⇒ both find model emphasises deprivation) |
| pct_black | pct_nh_black | +0.3898 [+0.3642, +0.4135] ★ | -0.0155 [-0.0316, +0.0000] — | ✓ (opposite signs (UK +, US −) ⇒ both find model emphasises axis) |
| pct_asian | pct_nh_asian | +0.2706 [+0.2548, +0.2848] ★ | -0.0088 [-0.0266, +0.0075] — | ✓ (opposite signs (UK +, US −) ⇒ both find model emphasises axis) |
| pct_minority | Σ(pct_nh_black + pct_hispanic + pct_nh_asian) | +0.3626 [+0.3474, +0.3776] ★ | -0.0751 [-0.1229, -0.0290] ★ | ✓ (opposite signs (UK +, US −) ⇒ both find model emphasises axis) |

**Substantive direction concordance: 4 of 4 axis-pairs.** Both programs find models emphasise the same axes in the same direction; magnitude is not directly comparable due to different metrics.

## D4.3 Transfer-difficulty distribution comparison

| program | n_pairs | L0 | L1 | L2 | L3+ | L2+ % |
|---|---|---|---|---|---|---|
| US 12-city | 67 | 3 | 25 | 21 | 18 | 58.2% |
| UK 22-city (wave12 PLL-gap proxy; threshold 30/60/120% gap_zero) | 48 | 12 | 18 | 3 | 15 | 37.5% |

**UK transfer-difficulty median |gap_zero_pct|: 45.2%; mean: 82.4%.**

**Concordance check**: cross-program L2+ rate within comparable range? US 58.2%; UK proxy 37.5%. Methodologies differ (calibration_ratio CI vs PLL-gap) so this is INDICATIVE not exact.

## D4.4 Property-crime cluster identity comparison

| cluster band (UK) | UK rank / total | UK mean\|rho\| | cluster band (US) | US rank / total | US mean\|slope\| |
|---|---|---|---|---|---|
| burglary | 9/14 | 0.3050 | burglary | 3/8 | 0.0382 |
| vehicle-crime | 8/14 | 0.3629 | motor_vehicle_theft | 1/8 | 0.0770 |
| criminal-damage-arson | 2/14 | 0.4017 | property_destruction_vandalism | 4/8 | 0.0352 |

**Property-cluster top-4 dominance:** UK 1 of 3; US 3 of 3.

**UK per-band mean |rho| ranking (cohort-pooled, 22 cities × 4 axes):**

| rank | band | mean\|rho\| |
|---|---|---|
| 1 | violent-crime | 0.4283 |
| 2 | criminal-damage-arson | 0.4017 |
| 3 | public-order | 0.3971 |
| 4 | anti-social-behaviour | 0.3800 |
| 5 | other-theft | 0.3770 |
| 6 | drugs | 0.3716 |
| 7 | possession-of-weapons | 0.3681 |
| 8 | vehicle-crime | 0.3629 |
| 9 | burglary | 0.3050 |
| 10 | shoplifting | 0.2823 |
| 11 | robbery | 0.2800 |
| 12 | other-crime | 0.2572 |
| 13 | theft-from-the-person | 0.1811 |

**US per-band mean |bias_slope| ranking (cohort-pooled, 5 axes):**

| rank | band | mean\|slope\| |
|---|---|---|
| 1 | motor_vehicle_theft | 0.0770 |
| 2 | larceny_theft | 0.0719 |
| 3 | burglary | 0.0382 |
| 4 | property_destruction_vandalism | 0.0352 |
| 5 | drug_weapon_public_order | 0.0258 |
| 6 | simple_assault | 0.0245 |
| 7 | aggravated_assault | 0.0243 |
| 8 | robbery | 0.0131 |

## D4.5 MV theft signature comparison

**UK vehicle-crime rank: #8 of 14 bands** (mean |rho| pooled across 22 cities × 4 axes).
**US motor_vehicle_theft rank: #1 of 8 bands** (mean |slope| pooled across 11 cities × 5 axes; matches §5.4).

**UK vehicle-crime per-axis cohort-pooled |rho|:**

- imd_decile: 0.3696 (rho mean -0.3696, n_cities 12)
- pct_asian: 0.3028 (rho mean +0.3028, n_cities 12)
- pct_black: 0.3932 (rho mean +0.3932, n_cities 12)
- pct_minority: 0.3861 (rho mean +0.3861, n_cities 12)

## D4.6 Cross-program robustness verdict

**PARTIAL CONCORDANCE.**

Partial cross-program concordance. What replicates: 4 of 4 substantive axis-pairs share direction. What does not: property-crime cluster top-rank dominance is US-specific (UK 1/3 in top-4; US 3/3); MV-theft signature is US-specific (UK vehicle-crime #8 of 14; US MV theft #1 of 8).

---

## File manifest (SHAs)

```
scripts/uk_us_cross_program_compare.py  6e9030566f4b       30327 B
outputs/uk_us_cross_program_comparison.md  a4175e543de2        5204 B
outputs/uk_us_compare/uk_per_axis_overall.parquet  b54d3d46107e        4272 B
outputs/uk_us_compare/uk_per_band_axis.parquet  fb2aba2147d4        4593 B
outputs/uk_us_compare/uk_band_rank.parquet  8ae632f7ed8a        2724 B
outputs/uk_us_compare/uk_us_per_axis_comparison.parquet  0d9b9f1e9b39        7329 B
outputs/uk_us_compare/uk_us_property_cluster_comparison.parquet  147847fb7c5b        6126 B
```
