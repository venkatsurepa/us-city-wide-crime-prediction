# Phase 4.1 D2 — Multi-collinearity Analysis

**Source:** `data/us/r9_cells/features.parquet`  •  **Date:** 2026-05-19
**Complete-case rows used:** 32,636 of 47,369 (68.90%) — drops cells with any null in the 13 candidate covariates.

## D2.1 — Pearson correlation matrix

| | `population` | `total_pop_bg` | `pct_nh_white` | `pct_nh_black` | `pct_nh_asian` | `pct_hispanic` | `pct_minority` | `median_hh_income` | `pct_below_poverty` | `pct_bachelors_plus` | `median_home_value` | `adi_natrank` | `adi_staternk` |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `population` | 1.00 | -0.07 | -0.04 | -0.04 | 0.16 | 0.01 | 0.05 | -0.05 | 0.02 | 0.01 | 0.12 | -0.15 | -0.10 |
| `total_pop_bg` | -0.07 | 1.00 | -0.16 | -0.05 | 0.09 | 0.23 | 0.18 | -0.03 | 0.04 | -0.10 | -0.03 | 0.03 | 0.04 |
| `pct_nh_white` | -0.04 | -0.16 | 1.00 | -0.64 | -0.01 | -0.45 | -0.99 | 0.59 | -0.47 | 0.74 | 0.50 | -0.61 | -0.68 |
| `pct_nh_black` | -0.04 | -0.05 | -0.64 | 1.00 | -0.33 | -0.22 | 0.64 | -0.49 | 0.48 | -0.48 | -0.48 | 0.63 | 0.60 |
| `pct_nh_asian` | 0.16 | 0.09 | -0.01 | -0.33 | 1.00 | -0.20 | 0.01 | 0.23 | -0.17 | 0.21 | 0.37 | -0.39 | -0.28 |
| `pct_hispanic` | 0.01 | 0.23 | -0.45 | -0.22 | -0.20 | 1.00 | 0.45 | -0.31 | 0.12 | -0.49 | -0.31 | 0.27 | 0.30 |
| `pct_minority` | 0.05 | 0.18 | -0.99 | 0.64 | 0.01 | 0.45 | 1.00 | -0.60 | 0.47 | -0.74 | -0.51 | 0.62 | 0.69 |
| `median_hh_income` | -0.05 | -0.03 | 0.59 | -0.49 | 0.23 | -0.31 | -0.60 | 1.00 | -0.59 | 0.76 | 0.76 | -0.72 | -0.72 |
| `pct_below_poverty` | 0.02 | 0.04 | -0.47 | 0.48 | -0.17 | 0.12 | 0.47 | -0.59 | 1.00 | -0.50 | -0.43 | 0.58 | 0.57 |
| `pct_bachelors_plus` | 0.01 | -0.10 | 0.74 | -0.48 | 0.21 | -0.49 | -0.74 | 0.76 | -0.50 | 1.00 | 0.68 | -0.72 | -0.75 |
| `median_home_value` | 0.12 | -0.03 | 0.50 | -0.48 | 0.37 | -0.31 | -0.51 | 0.76 | -0.43 | 0.68 | 1.00 | -0.80 | -0.71 |
| `adi_natrank` | -0.15 | 0.03 | -0.61 | 0.63 | -0.39 | 0.27 | 0.62 | -0.72 | 0.58 | -0.72 | -0.80 | 1.00 | 0.83 |
| `adi_staternk` | -0.10 | 0.04 | -0.68 | 0.60 | -0.28 | 0.30 | 0.69 | -0.72 | 0.57 | -0.75 | -0.71 | 0.83 | 1.00 |

## D2.2 — Flagged pairs

### High collinearity (|r| > 0.7)

| feature A | feature B | r |
|---|---|---:|
| `pct_nh_white` | `pct_minority` | -0.990 |
| `pct_nh_white` | `pct_bachelors_plus` | +0.738 |
| `pct_minority` | `pct_bachelors_plus` | -0.740 |
| `median_hh_income` | `pct_bachelors_plus` | +0.756 |
| `median_hh_income` | `median_home_value` | +0.756 |
| `median_hh_income` | `adi_natrank` | -0.716 |
| `median_hh_income` | `adi_staternk` | -0.723 |
| `pct_bachelors_plus` | `adi_natrank` | -0.724 |
| `pct_bachelors_plus` | `adi_staternk` | -0.750 |
| `median_home_value` | `adi_natrank` | -0.800 |
| `median_home_value` | `adi_staternk` | -0.715 |
| `adi_natrank` | `adi_staternk` | +0.834 |

### Moderate collinearity (0.5 < |r| ≤ 0.7)

| feature A | feature B | r |
|---|---|---:|
| `pct_nh_white` | `pct_nh_black` | -0.637 |
| `pct_nh_white` | `median_hh_income` | +0.594 |
| `pct_nh_white` | `median_home_value` | +0.503 |
| `pct_nh_white` | `adi_natrank` | -0.613 |
| `pct_nh_white` | `adi_staternk` | -0.682 |
| `pct_nh_black` | `pct_minority` | +0.640 |
| `pct_nh_black` | `adi_natrank` | +0.631 |
| `pct_nh_black` | `adi_staternk` | +0.602 |
| `pct_minority` | `median_hh_income` | -0.597 |
| `pct_minority` | `median_home_value` | -0.508 |
| `pct_minority` | `adi_natrank` | +0.616 |
| `pct_minority` | `adi_staternk` | +0.686 |
| `median_hh_income` | `pct_below_poverty` | -0.588 |
| `pct_below_poverty` | `pct_bachelors_plus` | -0.502 |
| `pct_below_poverty` | `adi_natrank` | +0.581 |
| `pct_below_poverty` | `adi_staternk` | +0.567 |
| `pct_bachelors_plus` | `median_home_value` | +0.678 |

## D2.3 — Variance Inflation Factor (VIF)

VIF computed by regressing each feature against all others. Standard interpretation: 
VIF > 10 = severe multicollinearity, VIF 5-10 = moderate, VIF < 5 = acceptable.

| feature | VIF |
|---|---:|
| `pct_nh_black` | 24.06 ⚠ severe |
| `pct_nh_white` | 22.50 ⚠ severe |
| `pct_hispanic` | 15.44 ⚠ severe |
| `pct_nh_asian` | 6.33 ⚠ moderate |
| `adi_natrank` | 5.64 ⚠ moderate |
| `adi_staternk` | 4.29 |
| `pct_bachelors_plus` | 4.17 |
| `median_hh_income` | 3.81 |
| `median_home_value` | 3.79 |
| `pct_below_poverty` | 1.83 |
| `population` | 1.14 |
| `total_pop_bg` | 1.10 |

## D2.4 — Stop-condition #2 check

**FAIL** — 1 pair(s) with |r| > 0.95 (modeling-redundant):
- `pct_nh_white` ↔ `pct_minority` (r = -0.990)

## D2.5 — Interpretation hooks for D3 decisions

- **`pct_minority` is a deterministic linear function** of `pct_nh_white` (`pct_minority = 100 - pct_nh_white`). Expect |r| = 1.0 between them. Modeling should keep at most one. If retained for fairness-axis interpretation, drop it from feature-regression covariates.
- **`adi_natrank` vs `adi_staternk`** are two encodings of the same construct; high collinearity expected and acceptable for descriptive purposes, but use only one in modeling.
- **`median_hh_income`, `pct_below_poverty`, `pct_bachelors_plus`, `median_home_value`** track each other (they are the components of the deprivation index ADI summarizes). Their pairwise correlations + cross-correlations with `adi_natrank` are the primary signal for **Decision E2** (fairness-axis specification).
- **`total_pop_bg` vs Kontur `population`**: cell-level Kontur pop is a fraction of the parent BG's ACS total_pop (7 r9 children per r8 → many r9s per BG). Modest correlation expected (size-of-BG signal carries through).
