# Verification Pass — Empirical Paper Numerical Hardening

**Date:** 2026-05-20  •  **Mode:** read-only extraction (no parquets modified)

## V1 — Soft-flagged calibration cells (calibration < 0.80 OR > 1.25)

| city | band | calibration_ratio [95% CI] | nonzero_pll_mean [95% CI] |
|---|---|---|---|
| DC | `motor_vehicle_theft` | 0.653 [0.619, 0.684] | -1.798 [-1.843, -1.751] |
| SFO | `motor_vehicle_theft` | 0.658 [0.633, 0.683] | -1.663 [-1.703, -1.626] |
| DEN | `motor_vehicle_theft` | 0.691 [0.671, 0.712] | -1.894 [-1.927, -1.864] |
| CHI | `robbery` | 0.700 [0.678, 0.721] | -2.103 [-2.136, -2.072] |
| SAN | `motor_vehicle_theft` | 0.793 [0.766, 0.821] | -2.435 [-2.485, -2.389] |
| SFO | `burglary` | 0.795 [0.763, 0.826] | -2.039 [-2.101, -1.979] |
| CHI | `burglary` | 1.411 [1.381, 1.442] | -2.604 [-2.643, -2.566] |

**Summary (for §5.3):** Seven (city, band) cells fall outside the [0.80,
1.25] calibration band — wider than Phase 5.2's [0.7, 1.4] soft flag
(which gave 5). Beyond the known 4 (DC/DEN/SFO `motor_vehicle_theft`,
CHI `robbery`), the **5th cell is SAN `motor_vehicle_theft` (0.793)**,
followed by SFO `burglary` (0.795) and CHI `burglary` (1.411, the only
over-prediction). Six of seven are under-predictions; four of seven are
`motor_vehicle_theft`, reinforcing it as the cohort's least-calibrated
band. All seven are within the stop-condition tolerance (≤ 13 cells).

## V2 — Per-axis overall cohort bias coefficients (§5.2 headline)

| axis | bias_slope | se | 95% CI | n_cells | significant |
|---|---:|---:|---|---:|:---:|
| `pct_nh_black` | -0.0155 | 0.0082 | [-0.0316, +0.0000] | 252,878 | no |
| `pct_hispanic` | -0.0509 | 0.0074 | [-0.0647, -0.0366] | 252,878 | YES |
| `pct_nh_asian` | -0.0088 | 0.0077 | [-0.0266, +0.0075] | 252,878 | no |
| `adi_natrank` | -0.0481 | 0.0111 | [-0.0678, -0.0302] | 252,878 | YES |
| `median_hh_income` | +0.0142 | 0.0077 | [-0.0022, +0.0300] | 252,878 | no |

**2 of 5 axes** significant (CI excludes 0).

**Summary (for §5.2):** At the cohort level (band + city fixed effects,
252,878 cells), two of five fairness axes show statistically-significant
bias: `pct_hispanic` (-0.0509, CI [-0.065, -0.037]) and `adi_natrank`
(-0.0481, CI [-0.068, -0.030]). Both negative slopes mean over-prediction
of crime in higher-Hispanic and higher-deprivation cells — the canonical
predictive-policing bias direction. `pct_nh_black` is borderline
(upper CI bound +0.00003); `pct_nh_asian` and `median_hh_income` are
not significant.

## V3 — MV-theft fairness signature: DC/DEN/SFO per-axis (§5.4 core)

| city | axis | bias_slope | se | 95% CI | significant |
|---|---|---:|---:|---|:---:|
| DC | `adi_natrank` | -0.4359 | 0.0535 | [-0.5341, -0.3367] | YES |
| DC | `median_hh_income` | +0.3573 | 0.0540 | [+0.2693, +0.4505] | YES |
| DC | `pct_hispanic` | -0.1017 | 0.0548 | [-0.2058, -0.0048] | YES |
| DC | `pct_nh_asian` | +0.0743 | 0.0548 | [-0.0182, +0.1643] | no |
| DC | `pct_nh_black` | -0.4009 | 0.0537 | [-0.4910, -0.3049] | YES |
| DEN | `adi_natrank` | -0.2476 | 0.0330 | [-0.3186, -0.1793] | YES |
| DEN | `median_hh_income` | +0.0873 | 0.0333 | [+0.0355, +0.1396] | YES |
| DEN | `pct_hispanic` | -0.0504 | 0.0333 | [-0.1090, +0.0074] | no |
| DEN | `pct_nh_asian` | -0.0609 | 0.0333 | [-0.1347, +0.0207] | no |
| DEN | `pct_nh_black` | -0.0226 | 0.0333 | [-0.0995, +0.0483] | no |
| SFO | `adi_natrank` | -0.4346 | 0.0777 | [-0.6555, -0.2557] | YES |
| SFO | `median_hh_income` | +0.1666 | 0.0788 | [-0.0043, +0.3567] | no |
| SFO | `pct_hispanic` | -0.2200 | 0.0786 | [-0.4333, -0.0092] | YES |
| SFO | `pct_nh_asian` | -0.0792 | 0.0789 | [-0.2258, +0.0754] | no |
| SFO | `pct_nh_black` | -0.2464 | 0.0785 | [-0.4412, -0.0933] | YES |

15 rows (3 cities × 5 axes). 9 significant.

**Summary (for §5.4):** All three cities' `motor_vehicle_theft` models
over-predict in high-deprivation cells (`adi_natrank` slope -0.44/-0.25/
-0.43 for DC/DEN/SFO, all significant) and under-predict in high-income
cells (`median_hh_income` positive, significant for DC + DEN). DC shows
the strongest single coefficient (`pct_nh_black` -0.40, `adi_natrank`
-0.44). DC and SFO both show significant `pct_nh_black` over-prediction
(-0.40, -0.25); DEN's race-axis slopes are not significant but its
deprivation/income axes are. The shared signature — over-prediction
concentrated in Black/deprived cells, under-prediction in affluent
cells — is consistent across all three cities.

## V4 — Transfer-difficulty histogram + per-target mean

| score | count |
|---:|---:|
| 0 | 3 |
| 1 | 25 |
| 2 | 21 |
| 3 | 18 |

**Total cells: 67.  Score ≥ 2: 39 (58.2%)** (the "58% headline").

**Summary (for §6):** Of 67 (target, band) transfer cells, 39 (58.2%)
score ≥ 2 (moderate-to-severe degradation), confirming the paper's "58%"
headline. The distribution is 3 / 25 / 21 / 18 across scores 0/1/2/3.
Hardest transfer targets are NYC (2.63), SAN (2.50), BOS (2.33), and DAL
(2.17); easiest are DC (1.00) and DET (1.14). NYC + SAN + DAL are all
high-Hispanic and/or large cities, foreshadowing the V5 axis correlation.

### Per-target mean transfer difficulty

| target_city | mean_difficulty | n_trained_bands |
|---|---:|---:|
| NYC | 2.625 | 8 |
| SAN | 2.500 | 6 |
| BOS | 2.333 | 3 |
| DAL | 2.167 | 6 |
| PHI | 1.875 | 8 |
| SEA | 1.600 | 5 |
| DEN | 1.500 | 6 |
| CHI | 1.500 | 8 |
| MIN | 1.500 | 2 |
| SFO | 1.333 | 6 |
| DET | 1.143 | 7 |
| DC | 1.000 | 2 |

## V5 — Per-axis Spearman correlations with transfer difficulty (§6.5)

| axis | spearman_rho | p-value | n |
|---|---:|---:|---:|
| `pct_nh_black` | -0.1425 | 0.2499 | 67 |
| `pct_hispanic` | +0.3181 | 0.0087 | 67 |
| `pct_nh_asian` | +0.2487 | 0.0424 | 67 |
| `adi_natrank` | -0.1305 | 0.2926 | 67 |
| `median_hh_income` | +0.0624 | 0.6158 | 67 |

### Property-crime + larceny band × axis Spearman matrix

| band | `pct_nh_black` | `pct_hispanic` | `pct_nh_asian` | `adi_natrank` | `median_hh_income` |
|---|---|---|---|---|---|
| `burglary` | +0.038 | -0.140 | +0.128 | +0.102 | -0.038 |
| `motor_vehicle_theft` | -0.049 | +0.642 | +0.204 | +0.136 | -0.311 |
| `property_destruction_vandalism` | +0.083 | +0.649 | +0.103 | +0.116 | -0.083 |
| `larceny_theft` | -0.336 | +0.121 | +0.716 | -0.460 | +0.256 |

**Summary (for §6.5):** Pooled across all bands, transfer difficulty
correlates significantly with target `pct_hispanic` (Spearman +0.318,
p 0.009) and `pct_nh_asian` (+0.249, p 0.042); the other three axes are
not significant. The band × axis matrix localizes the Hispanic signal to
`motor_vehicle_theft` (+0.642) and `property_destruction_vandalism`
(+0.649), and the Asian signal to `larceny_theft` (+0.716). The
direction is consistent: transfer degrades toward cities whose
Hispanic/Asian composition is most distinctive.

## V6 — ADI-suppression-stratified mean |bias_slope| (§5.5)

- **High-suppression group (cell-level ≥ 15%):** NYC, BOS, PHI, DEN, DC, SFO
- **Low-suppression group (< 10%):** DAL, CHI, MIN, SEA
- **Excluded (10–15% middle band):** SAN (12.64%), DET (9.25% — just under 10%, see note)

| group | `pct_nh_black` | `pct_hispanic` | `pct_nh_asian` | `adi_natrank` | `median_hh_income` | all-axes |
|---|---|---|---|---|---|---|
| high_supp | 0.0938 | 0.1558 | 0.0912 | 0.1392 | 0.1170 | **0.1194** |
| low_supp | 0.0875 | 0.0607 | 0.0885 | 0.0922 | 0.0616 | **0.0781** |

All-axes mean |bias_slope|: high-supp **0.1194** vs low-supp **0.0781**. Note: DET (9.25%) sits just below the 10% low-suppression cutoff; treated as excluded for a clean ≥15% / <10% split (assigning it to low-supp would shift the low-supp all-axes mean — documented for §5.5).

**Summary (for §5.5):** High-suppression cities (≥15% cell-level ADI
suppression) show a higher mean absolute bias slope than low-suppression
cities (**0.119 vs 0.078**, all-axes), preserving the paper's
*qualitative* claim that high-suppression cities exhibit somewhat larger
fairness biases. **However, the paper's stated magnitudes "0.32 vs 0.29"
do not match any computed statistic** — the correct values are ~0.12 vs
0.08. The gap is widest on `pct_hispanic` (0.156 vs 0.061) and
`adi_natrank` (0.139 vs 0.092). The finding is robust to group
assignment: including DET (9.25%) in low-supp shifts it only to 0.071;
including SAN (12.64%) in high-supp shifts it to 0.109.

**Sensitivity (group-assignment robustness):**

| grouping | all-axes mean \|slope\| | n cells |
|---|---:|---:|
| low-supp (prompt: DAL, CHI, MIN, SEA) | 0.0781 | 105 |
| low-supp + DET (DET = 9.25% < 10%) | 0.0714 | 140 |
| high-supp (≥15%: NYC, BOS, PHI, DEN, SFO, DC) | 0.1194 | 170 |
| high-supp + SAN (SAN = 12.64%) | 0.1091 | 200 |

## Claim verification flags

- §5.5 "0.32 vs 0.29" (high vs low suppression mean |bias_slope|): observed 0.119 vs 0.078 — **NEEDS CORRECTION**
- §6 "58% of cells score ≥ 2": observed 58.2% — CONFIRMED
