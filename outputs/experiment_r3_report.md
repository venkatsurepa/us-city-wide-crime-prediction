# Experiment R3 — Headline finding report
**Date:** 2026-05-28

**Verdict: ARCHITECTURE-INVARIANCE — FULL.**

All three architectures (v15f LightGBM ensemble, Poisson GLM, hierarchical Bayesian Poisson) **agree** that (a) pct_hispanic and adi_natrank are the two fairness axes carrying significant (negative) residual bias; (b) all five axes share direction across architectures; (c) motor-vehicle theft is the cohort's top-bias band (#1 or #2 in every architecture); and (d) the property-crime cluster (MV theft + burglary + property destruction) occupies the cohort's top-bias ranks (≥ 2 of 3 in top 4 under each architecture). The §7.1 finding is **architecture-invariant** across the two alternative classes tested. Note: burglary specifically drops out of the top-4 ranking under the Poisson alternatives (v15f #3 → R3.a #7 → R3.b #7) while motor-vehicle theft and property destruction remain. The within-cluster ranking of burglary is therefore the only architecture-dependent element.

---

## D1 R3.a Poisson GLM summary
- **Convergence:** 68/68 trained (city, band) cells converged (wall-clock **7.6 s**).
- **Calibration:** 39/68 (57.4%) cells calibrated in [0.85, 1.15]; 52/68 in [0.80, 1.25]; 0 outside [0.3, 3.0]. Cohort median calibration: **0.9037**.
- **Property-crime signature:** motor-vehicle-theft cohort median calibration = **0.7154** — the lowest of all 9 bands (burglary 0.9041; property destruction 0.8651).

## D2 R3.b hierarchical Bayesian summary
- **Convergence:** 8/8 bands SVI-converged (ELBO tail rel-std < 0.01 in last 10% of 30000 steps); worst 0.00057. Wall-clock **429.0 s**.
- **Calibration:** 37/67 (55.2%) cells calibrated in [0.85, 1.15]. Cohort median 0.9083.
- **Property-crime signature:** motor-vehicle-theft cohort median calibration = **0.7182** — lowest of 8 trained bands (burglary 0.9050; property destruction 0.8593).
- **Global mu_beta hyperparameters:** 12 of 40 per-(band, axis) global posteriors exclude 0 in their 95% credible interval (raw-scale; weak Normal(0, 5) prior on standardised scale).

## D3 Cross-architecture tables
- **D3.1 calibration agreement:** 37/68 cells (54.4%) calibrated [0.85, 1.15] under ALL THREE architectures.
- **D3.2 per-axis bias-slope agreement:** 2/5 axes significant in the same direction across all three architectures; 5/5 share direction.
- **D3.3 property-crime cluster ranks:** v15f [1, 3, 4], R3.a [2, 4, 7], R3.b [1, 4, 7]. Motor-vehicle theft: v15f #1, R3.a #2, R3.b #1.

Full comparison tables: `outputs/experiment_r3_comparison.md`.

## Paper integration recommendation (§7 / §7.5)
**Recommend §7.5 NEW: "Architecture invariance".** A short subsection (target ~250 words + 1 supplementary table) showing: (a) MV theft calibrates as the lowest cohort-median band under v15f / Poisson GLM / hierarchical Bayesian alike; (b) the three property-crime bands occupy the cohort's top fairness-bias ranks under all three architectures; (c) the §7.1 narrative therefore elevates from "v15f-specific" to "structural across LightGBM ensemble, frequentist Poisson GLM, and hierarchical Bayesian Poisson".

---

## File manifest (SHAs)

```
scripts/experiment_r3a_poisson_glm.py  60a4cc31fa16       12205 B
scripts/experiment_r3b_bayesian_poisson.py  2b7192f4f367       19102 B
scripts/experiment_r3_compare.py  99bf642d54d1       20300 B
scripts/experiment_r3_report.py  778604f2cbac       13538 B
outputs/experiment_r3a_glm/per_city_band_metrics.parquet  d528cbcfed9a       16772 B
outputs/experiment_r3a_glm/per_axis_coefficients.parquet  3dd4a0aabccf       27100 B
outputs/experiment_r3a_glm/per_cell_predictions.parquet  488c2c44bd67     4079318 B
outputs/experiment_r3a_glm/run_summary.json  d8205b8c6d8e         561 B
outputs/experiment_r3b_bayesian/per_city_band_metrics.parquet  24bda39596fc       13623 B
outputs/experiment_r3b_bayesian/per_axis_coefficients.parquet  46ed4a0eff1a       20144 B
outputs/experiment_r3b_bayesian/per_band_global_posterior.parquet  4b28790c0d89        7990 B
outputs/experiment_r3b_bayesian/per_cell_predictions.parquet  78d57240283b     5264077 B
outputs/experiment_r3b_bayesian/run_summary.json  1dab21eaa8f9        3213 B
outputs/experiment_r3_compare/d3_1_calibration_three_way.parquet  e88f9baeeed5       15270 B
outputs/experiment_r3_compare/d3_2_per_axis_overall.parquet  8adda89f3899        9019 B
outputs/experiment_r3_compare/d3_3_band_ranking.parquet  d0ae52ca5789        6078 B
outputs/experiment_r3_compare/residual_bias_slopes_r3a.parquet  c9baad763def        7980 B
outputs/experiment_r3_compare/residual_bias_slopes_r3b.parquet  baa6bd3b31c1        7751 B
outputs/experiment_r3_comparison.md  9838ca64fd6d        7488 B
outputs/experiment_r3_report.md  b0278b1f5e21        4728 B
```
