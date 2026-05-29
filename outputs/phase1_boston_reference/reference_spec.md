# Phase 1 D4 — v15f Boston reference build

**Date:** 2026-05-15

## Script invocation

```bash
for SEED in 1 2 3 4 5; do
  python phase2_wave2_per_city_lgb_v15f_ensemble.py \
    --city boston \
    --data-dir <RHYO_PARENT>/data \
    --out-dir outputs/phase1_boston_reference/v15f_runs \
    --seed $SEED \
    --split-strategy paired_season
done
```

## Training config (echoed by the script)

- **Loss objective**: poisson (default)
- **Granularity**: monthly
- **Split strategy**: `paired_season` — train [0,23] (24 mo), val/test interleaved across year-3 months (24-38, n_bins=39 after the 28-day partial-bin drop). For Boston this yields val=8 bins (even offsets) / test=7 bins (odd offsets), per the four-city paper §3.3 interleaved year-3 design.
- **Features**: BASELINE_FEATURE_COLS (14 cols) — log_pop_kontur, lag_{1,3,6}, rm_{2,4,6,12}, quarter, trend_slope_6, nb_sum_1t, other_types_sum_1t, other_types_sum_rm_4, type_rank_in_cell. Boston has no per-type feature drops (CITY_TYPE_DROPS empty for boston).
- **LGB params**: lr=0.05, num_leaves=31, num_boost_round=500, early_stopping=30; seeds = LGB seed + bagging_seed + feature_fraction_seed + data_random_seed all set to the CLI --seed.
- **Bands trained**: band_0, band_1, band_2, band_4. band_3 (drugs/weapons, ~7,867 events) falls below the default MIN_CATEGORY_EVENTS=10,000 threshold and is filtered out by the script. The smoke-test gate will compare the same 4 bands.

## Metric definitions

- **`calibration_ratio`** = Σ μ_pred / Σ y_true over the test set. 1.0 = perfect aggregate calibration; >1 = systematic over-prediction.
- **`nonzero_pll_mean`** = mean of the per-row Poisson log-likelihood `y·log μ − μ − log Γ(y+1)` taken over test rows where `y_true > 0`. Mirrors the four-city paper's PLL definition with the support restricted to observed-incident rows.
- The `test_pll` reported in `aggregate_metrics.json` is the row-mean PLL over **all** test rows (zeros included). The post-processor cross-checks that this exact quantity, recomputed from the cell-level reconstruction, matches the script's logged value to ≤1e-6 — confirming the reconstructed predictions are bit-equivalent to what the script trained.

## Bootstrap design

- **Resampling unit**: h3_r9 cell (cluster bootstrap). All (time_bin, type) rows belonging to a resampled cell move together. This matches the four-city paper §3.5/§3.6 cell-level bootstrap.
- **Iterations**: 1,000 per (seed, band) × 5 seeds = 5,000 metric values per band.
- **CI**: percentile method, 2.5% / 97.5% across the 5,000 bootstrap values per band.
- **RNG**: numpy `default_rng(seed=10000 + 100*lgb_seed + ord(band[-1]))` — independent stream per (seed, band).

## Point estimates + 95% CIs (per band)

| band | n_bootstrap | cal_ratio (point [CI]) | nonzero_pll_mean (point [CI]) |
|---|--:|---|---|
| band_0 | 5000 | 1.0215 [0.9793, 1.0658] | -1.9219 [-1.9818, -1.8645] |
| band_1 | 5000 | 1.0709 [1.0284, 1.1138] | -2.1080 [-2.2041, -2.0173] |
| band_2 | 5000 | 0.9809 [0.9452, 1.0171] | -1.9737 [-2.0615, -1.8901] |
| band_4 | 5000 | 1.1191 [1.0753, 1.1659] | -1.8002 [-1.8525, -1.7474] |

## Per-seed point estimates (for drift inspection)

| seed | band | n_test_rows | n_test_cells | n_test_nonzero_rows | test_pll (script) | test_pll (recomputed) | drift | calibration_ratio_point | nonzero_pll_mean_point |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | band_0 | 7217 | 1031 | 1881 | -0.6902 | -0.6902 | 0.0e+00 | 1.0180 | -1.9241 |
| 1 | band_1 | 7217 | 1031 | 1871 | -0.7284 | -0.7284 | 0.0e+00 | 1.0661 | -2.1098 |
| 1 | band_2 | 7217 | 1031 | 1796 | -0.6703 | -0.6703 | 0.0e+00 | 0.9832 | -1.9746 |
| 1 | band_4 | 7217 | 1031 | 1941 | -0.6896 | -0.6896 | 0.0e+00 | 1.1220 | -1.7995 |
| 2 | band_0 | 7217 | 1031 | 1881 | -0.6910 | -0.6910 | 0.0e+00 | 1.0229 | -1.9237 |
| 2 | band_1 | 7217 | 1031 | 1871 | -0.7275 | -0.7275 | 0.0e+00 | 1.0706 | -2.1054 |
| 2 | band_2 | 7217 | 1031 | 1796 | -0.6698 | -0.6698 | 0.0e+00 | 0.9804 | -1.9731 |
| 2 | band_4 | 7217 | 1031 | 1941 | -0.6892 | -0.6892 | 0.0e+00 | 1.1159 | -1.8024 |
| 3 | band_0 | 7217 | 1031 | 1881 | -0.6897 | -0.6897 | 0.0e+00 | 1.0230 | -1.9183 |
| 3 | band_1 | 7217 | 1031 | 1871 | -0.7278 | -0.7278 | 0.0e+00 | 1.0764 | -2.1098 |
| 3 | band_2 | 7217 | 1031 | 1796 | -0.6695 | -0.6695 | 0.0e+00 | 0.9804 | -1.9761 |
| 3 | band_4 | 7217 | 1031 | 1941 | -0.6894 | -0.6894 | 0.0e+00 | 1.1183 | -1.8023 |
| 4 | band_0 | 7217 | 1031 | 1881 | -0.6911 | -0.6911 | 0.0e+00 | 1.0252 | -1.9206 |
| 4 | band_1 | 7217 | 1031 | 1871 | -0.7267 | -0.7267 | 0.0e+00 | 1.0686 | -2.1054 |
| 4 | band_2 | 7217 | 1031 | 1796 | -0.6699 | -0.6699 | 0.0e+00 | 0.9815 | -1.9705 |
| 4 | band_4 | 7217 | 1031 | 1941 | -0.6897 | -0.6897 | 0.0e+00 | 1.1226 | -1.7958 |
| 5 | band_0 | 7217 | 1031 | 1881 | -0.6906 | -0.6906 | 0.0e+00 | 1.0186 | -1.9228 |
| 5 | band_1 | 7217 | 1031 | 1871 | -0.7287 | -0.7287 | 0.0e+00 | 1.0726 | -2.1097 |
| 5 | band_2 | 7217 | 1031 | 1796 | -0.6711 | -0.6711 | 0.0e+00 | 0.9793 | -1.9742 |
| 5 | band_4 | 7217 | 1031 | 1941 | -0.6893 | -0.6893 | 0.0e+00 | 1.1165 | -1.8013 |

## Smoke-test gate consumption

This reference parquet (`reference_metrics.parquet`) is the Phase 1 comparison target. When the operator's D1-exec parquet arrives at `data/us/bos/events.parquet`, the smoke-test gate (see `outputs/phase1_smoke_test_report.md`) will:

1. Derive a four-city-schema view from the unified parquet via `mappings/unified_to_boston_k5.csv`.
2. Run the same v15f script with the same 5 seeds and the `paired_season` split against the derived parquet.
3. Reconstruct cell-level predictions and re-bootstrap with identical design.
4. For each band, assert the smoke-test 95% CI overlaps the reference 95% CI on **both** `calibration_ratio` and `nonzero_pll_mean`. Overlap on every band => Phase 1 closes; any disjoint CI => STOP and escalate with parquet diff.