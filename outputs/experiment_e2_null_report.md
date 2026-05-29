# Experiment E2 — NULL-Model Comparison

**Date:** 2026-05-22 • **Status:** COMPLETE • **Runtime:** training 3,102 s
(12 cities × 5 seeds, 10K threshold) + metrics/residuals/audit.

## Question

Do the five E2.b fairness axes (`pct_nh_black`, `pct_hispanic`, `pct_nh_asian`,
`adi_natrank`, `median_hh_income`) + the `adi_suppressed` flag carry **independent
predictive signal**, or are they redundant given the population-density baseline
and the model-internal temporal / cross-type features? We retrain v15f with those
6 features **withheld from training** (the "NULL" model: 14 baseline features
only) and compare against the canonical Phase 5.2 with-axes baseline.

The 6 withheld columns are still merged into the feature grid (unused by the
NULL model) so the **fairness audit can regress NULL residuals against them** —
testing whether §5's bias patterns persist when v15f has no direct access to the
demographic axes.

## Design

| | Baseline (Phase 5.2) | NULL (E2) |
|---|---|---|
| Features trained | 20 (14 baseline + 6 axes) | **14 baseline only** |
| Threshold | 10,000 events | 10,000 events |
| Cities × seeds | 12 × 5 | 12 × 5 |
| Trained cells | 68 / 132 | **68 / 132 (identical participation)** |

Band participation is identical (68 cells) — confirmed — so the comparison is
exactly paired per (city, band).

## D3 — Per-(city, band) prediction comparison (68 paired cells)

Δ = NULL − baseline. Paired bootstrap = 1,000 resamples of the 68 cells.

| Metric | Cohort mean | Std | 95% paired-bootstrap CI | Excludes 0? |
|---|---|---|---|---|
| Δ calibration_ratio | +0.0048 | 0.0084 | [+0.0029, +0.0069] | **yes** |
| Δ nonzero_pll_mean | **−0.0099** | 0.0107 | **[−0.0124, −0.0074]** | **yes** |
| Δ \|calibration−1\| (distance to perfect) | −0.0038 | — | [−0.0059, −0.0018] | yes |

- **NULL is worse on predictive log-likelihood in 57 / 68 cells** (Δ PLL < 0).
- But the **effect size is tiny**: 94.1 % of cells move calibration by < 0.02,
  and **100 % by < 0.05**. The mean PLL penalty (−0.0099) is ≈ 0.45 % of the
  baseline nonzero-PLL level (−2.18).
- Counter-intuitively, removing the axes nudges the cohort *slightly closer* to
  perfect calibration in aggregate (Δ\|cal−1\| = −0.0038): the axes mildly
  increase dispersion of point predictions while improving likelihood.

Largest per-band PLL penalties from dropping the axes (axes most load-bearing):
`robbery` −0.0171, `motor_vehicle_theft` −0.0154, `drug_weapon_public_order`
−0.0135, `property_destruction_vandalism` −0.0129. Smallest: `sexual_assault`
−0.0004 (NYC-only), `larceny_theft` −0.0039, `aggravated_assault` −0.0045.
The property/vice bands lean on the axes most — consistent with §8.13.

## D4 — Fairness audit on NULL predictions (per-axis overall)

| Axis | Baseline slope (sig) | NULL slope (sig) | Change |
|---|---|---|---|
| `pct_nh_black` | −0.0155 (n.s.) | **+0.1292 (sig)** | flips sign, becomes significant |
| `pct_hispanic` | −0.0509 (sig) | −0.0279 (sig) | same sign, weaker |
| `pct_nh_asian` | −0.0088 (n.s.) | **−0.0479 (sig)** | strengthens, becomes significant |
| `adi_natrank` | −0.0481 (sig) | **+0.0737 (sig)** | flips sign, becomes significant |
| `median_hh_income` | +0.0142 (n.s.) | **−0.0864 (sig)** | flips sign, becomes significant |

Removing the axes from training takes the residual-bias picture from **2 / 5
significant axes to 5 / 5**, with three axes flipping sign. Mechanism: when v15f
*can* use the demographic axes it **absorbs** the demographic structure into its
point predictions, so only a modest residual–axis correlation remains (what §5
measures). With the axes withheld, that structure cannot be absorbed and leaks
fully into the residuals. The sign flips are informative — e.g. `pct_nh_black`
goes from −0.016 (faint over-prediction in high-Black cells, with axes) to
**+0.129 (under-prediction in high-Black cells, density-only)**: a pure
density model systematically *under-predicts* in high-minority / high-deprivation
cells, and the axes are precisely what let the model lift those predictions.

## Headline finding

**The fairness axes carry a small but statistically robust independent predictive
signal — they are NOT density-redundant — though their contribution to point
prediction is marginal.**

1. **Prediction (effect size marginal):** the cohort-mean Δ nonzero-PLL 95 % CI
   is [−0.0124, −0.0074] — excludes zero, NULL worse in 57/68 cells — but 94 % of
   cells shift calibration by < 0.02. This squares with §4.4's 7.2 % aggregate
   gain importance: the axes add real-but-small signal on top of density+temporal.

2. **Audit (effect substantial):** withholding the axes changes the §5 audit
   materially (2/5 → 5/5 significant; 3 sign flips). This **validates §5** — the
   bias audit is testing structure v15f actually uses to predict, not an artifact:
   the with-axes residual bias is *attenuated* precisely because the model has
   absorbed demographic signal.

**Paper integration.** §4.4: cite the paired-bootstrap CI as direct evidence the
7.2 % importance is a real (if small) independent contribution, not collinear
noise. §5: add the NULL audit as a robustness anchor — the demographic axes are
load-bearing for the model's spatial allocation, so the documented over-prediction
in high-`pct_hispanic` / high-`adi_natrank` cells reflects signal the model
consumes; a density-only model would exhibit *larger* and broader residual bias
(5/5 axes), under-predicting in high-minority cells.

## Outputs

- `outputs/experiment_e2_null/null_metrics.parquet` (68 cells, bootstrap CIs)
- `outputs/experiment_e2_null/per_seed_point_estimates.parquet` (340 rows)
- `outputs/experiment_e2_null/comparison.parquet` + `comparison_summary.json`
- `outputs/experiment_e2_null/residuals_per_cell.parquet` (2.97 M rows)
- `outputs/experiment_e2_null/fairness_audit_{per_cell,cohort_band,overall}.parquet`
- `outputs/experiment_e2_null/v15f_runs/` (12 cities × 5 seeds, 14-feature models)

## Stop-condition check

All 68 NULL cells have calibration in [0.3, 3.0] (0 flagged). Memory peak well
under 50 GB throughout. No training failures.
