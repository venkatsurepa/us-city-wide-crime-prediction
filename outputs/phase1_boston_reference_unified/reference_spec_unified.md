# Phase 1 — re-derived D4 Boston reference (unified→K5 path)

**Date:** 2026-05-15

## Purpose

Re-derive the v15f Boston reference under the same unified→K5 mapping the US-adapter smoke-test uses, so the two pipelines can be CI-compared apples-to-apples. The original D4 build at `outputs/phase1_boston_reference/` applies `boston/category_mapping.json` BPD-K5 directly to the four-city parquet's `original_category`; this re-derivation instead routes through the unified-11 taxonomy then collapses to K5, matching what the US-adapter ingest produces structurally.

## Pipeline

1. Load `../data/boston/events.parquet` (115,532 rows).
2. Apply `mappings/boston_fourcity_description_to_unified.csv` (description -> 11 unified slugs or OOS_admin/OOS_spec_omit).
3. Drop OOS_* rows.
4. Apply `mappings/unified_to_boston_k5.csv` (11 slugs -> 5 K5 bands).
5. Write `data/us/bos/events_fourcity_reference_unified.parquet`.
6. Run `phase2_wave2_per_city_lgb_v15f_ensemble.py --city boston --boston-taxonomy native_nibrs --split-strategy paired_season --seed N` for N in 1..5.
7. Reconstruct cell-level predictions via the same logic in `build_phase1_boston_reference.py`; cluster-bootstrap 1000 × 5 seeds = 5000 percentile-method 95% CIs per band.

## Point estimates + 95% CIs (per band)

| band | n_bootstrap | cal_ratio (point [CI]) | nonzero_pll_mean (point [CI]) |
|---|--:|---|---|
| band_0 | 5000 | 0.9965 [0.9626, 1.0295] | -1.8547 [-1.9164, -1.7973] |
| band_1 | 5000 | 1.0578 [1.0102, 1.1050] | -2.1595 [-2.2527, -2.0613] |
| band_3 | 5000 | 0.9422 [0.8725, 1.0265] | -2.4394 [-2.6117, -2.2855] |
| band_4 | 5000 | 1.1269 [1.0810, 1.1758] | -1.7977 [-1.8520, -1.7464] |

## Per-seed point estimates (drift inspection)

| seed | band | n_test_rows | n_test_cells | n_test_nonzero_rows | test_pll (script) | test_pll (recomputed) | drift | calibration_ratio_point | nonzero_pll_mean_point |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | band_0 | 7028 | 1004 | 2005 | -0.7308 | -0.7308 | 0.0e+00 | 1.0003 | -1.8491 |
| 1 | band_1 | 7028 | 1004 | 1676 | -0.6839 | -0.6839 | 0.0e+00 | 1.0558 | -2.1574 |
| 1 | band_3 | 7028 | 1004 | 901 | -0.4253 | -0.4253 | 0.0e+00 | 0.9616 | -2.4137 |
| 1 | band_4 | 7028 | 1004 | 1941 | -0.7089 | -0.7089 | 0.0e+00 | 1.1259 | -1.7986 |
| 2 | band_0 | 7028 | 1004 | 2005 | -0.7316 | -0.7316 | 0.0e+00 | 0.9939 | -1.8583 |
| 2 | band_1 | 7028 | 1004 | 1676 | -0.6843 | -0.6843 | 0.0e+00 | 1.0537 | -2.1569 |
| 2 | band_3 | 7028 | 1004 | 901 | -0.4259 | -0.4259 | 0.0e+00 | 0.9389 | -2.4461 |
| 2 | band_4 | 7028 | 1004 | 1941 | -0.7083 | -0.7083 | 0.0e+00 | 1.1281 | -1.8025 |
| 3 | band_0 | 7028 | 1004 | 2005 | -0.7308 | -0.7308 | 0.0e+00 | 1.0013 | -1.8520 |
| 3 | band_1 | 7028 | 1004 | 1676 | -0.6838 | -0.6838 | 0.0e+00 | 1.0589 | -2.1550 |
| 3 | band_3 | 7028 | 1004 | 901 | -0.4239 | -0.4239 | 0.0e+00 | 0.9348 | -2.4499 |
| 3 | band_4 | 7028 | 1004 | 1941 | -0.7079 | -0.7079 | 0.0e+00 | 1.1271 | -1.7925 |
| 4 | band_0 | 7028 | 1004 | 2005 | -0.7308 | -0.7308 | 0.0e+00 | 0.9922 | -1.8591 |
| 4 | band_1 | 7028 | 1004 | 1676 | -0.6866 | -0.6866 | 0.0e+00 | 1.0608 | -2.1664 |
| 4 | band_3 | 7028 | 1004 | 901 | -0.4257 | -0.4257 | 0.0e+00 | 0.9429 | -2.4312 |
| 4 | band_4 | 7028 | 1004 | 1941 | -0.7078 | -0.7078 | 0.0e+00 | 1.1251 | -1.7997 |
| 5 | band_0 | 7028 | 1004 | 2005 | -0.7306 | -0.7306 | 0.0e+00 | 0.9950 | -1.8548 |
| 5 | band_1 | 7028 | 1004 | 1676 | -0.6845 | -0.6845 | 0.0e+00 | 1.0601 | -2.1617 |
| 5 | band_3 | 7028 | 1004 | 901 | -0.4248 | -0.4248 | 0.0e+00 | 0.9329 | -2.4559 |
| 5 | band_4 | 7028 | 1004 | 1941 | -0.7087 | -0.7087 | 0.0e+00 | 1.1285 | -1.7953 |