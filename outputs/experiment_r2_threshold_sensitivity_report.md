# Experiment R2 — 10K-Threshold Sensitivity

**Date:** 2026-05-22 • **Status:** COMPLETE • **Training runtime:** 5K = 3,801 s,
2.5K = 5,066 s (each 12 cities × 5 seeds).

## Question

The canonical analysis trains a (city, band) model only when the band has
≥ 10,000 events. Are the §5 (fairness audit) and §6 (transfer) substantive
conclusions **robust** to that threshold, or are they an artifact of which cells
clear 10K? We retrain the full 20-feature model at **5,000** and **2,500** and
re-run the Phase 6 audit + Phase 7 transfer at each.

## Trained-cell counts

| Threshold | Trained cells / 132 | New cells vs 10K |
|---|---|---|
| 10K (canonical) | 68 | — |
| 5K | **81** | +13 |
| 2.5K | **93** | +25 |

(Spec anticipated 81 / 95; 2.5K realised 93.)

### ⚠ Sub-threshold degeneracy (stop-condition #3 — flagged, not halted)

At 2.5K, **2 cells are catastrophically miscalibrated**: `DC aggravated_assault`
(calibration 0.000148) and `DC burglary` (0.000098). DC is a UCR-Part-I-only
publisher (7/11 category participation); at 2,500 events these bands have ~1,000
test events spread over 16,020 cells, and the model massively over-allocates
(mu ≫ y). Their residuals (~−600 PLL) **dominate the pooled OLS** and, if left in,
corrupt the 2.5K overall audit (e.g. `pct_hispanic` slope → −4.33, `pct_nh_black`
→ +3.62 — physically meaningless). **All 2.5K audit numbers below exclude these
2 cells (91-cell clean audit).** This degeneracy is itself direct evidence *for*
a floor on per-cell event counts — i.e. for the 10K choice.

## D5a — Per-axis overall bias coefficients (3 thresholds × 5 axes)

Slope = residual change per 1 SD of axis (negative = over-prediction in
high-axis cells). `(S)` = 95% bootstrap CI excludes 0.

| Axis | 10K | 5K | 2.5K (clean) |
|---|---|---|---|
| `pct_nh_black` | −0.0155 (n.s.) | −0.0125 (n.s.) | −0.0113 (n.s.) |
| `pct_hispanic` | **−0.0509 (S)** | **−0.0471 (S)** | **−0.0441 (S)** |
| `pct_nh_asian` | −0.0088 (n.s.) | −0.0084 (n.s.) | −0.0078 (n.s.) |
| `adi_natrank` | **−0.0481 (S)** | **−0.0413 (S)** | **−0.0394 (S)** |
| `median_hh_income` | +0.0142 (n.s.) | +0.0126 (n.s.) | +0.0109 (n.s.) |

**Identical sign and significance pattern at all three thresholds.** The same
two axes (`pct_hispanic`, `adi_natrank`) are significant and negative — the §5.3
"over-prediction in high-Hispanic / high-deprivation cells" headline. Magnitudes
attenuate monotonically as the threshold drops (smaller, noisier cells dilute the
slope) but never change direction or cross significance.

## D5b — Transfer-difficulty distribution (3 thresholds)

| Threshold | L0 | L1 | L2 | L3 | n | **L2+ %** | Hardest targets |
|---|---|---|---|---|---|---|---|
| 10K | 3 | 25 | 21 | 18 | 67 | **58.2 %** | NYC 2.62, SAN 2.50, BOS 2.33, DAL 2.17 |
| 5K | 2 | 34 | 19 | 26 | 81 | **55.6 %** | NYC 2.78, SAN 2.43, DAL 2.38, PHI 2.12 |
| 2.5K | 3 | 27 | 19 | 44 | 93 | **67.7 %** | SAN 2.88, NYC 2.67, BOS 2.29, DAL 2.25 |

The §6 headline ("majority of (target, band) cells are non-trivial to transfer,
≥ Level 2") holds across the range: 55.6 %–67.7 %. The rise at 2.5K is expected —
the extra low-count cells transfer worse — and the **hardest-target ranking is
stable**: NYC and SAN top all three thresholds, with DAL and BOS persistently in
the top four. Cross-pair median calibration: 0.927 → 0.909 → 0.879 (degrades
gently as weaker cells enter, stays well-calibrated).

## D5c — Property-crime cluster bias ranking (mean |bias_slope| per band)

| Band | 10K | 5K | 2.5K (clean) |
|---|---|---|---|
| `motor_vehicle_theft` | **0.0770** | **0.0764** | **0.0738** |
| `burglary` | 0.0382 | 0.0353 | 0.0336 |
| `property_destruction_vandalism` | 0.0352 | 0.0353 | 0.0345 |

**Motor-vehicle-theft is the most fairness-biased property band at every
threshold** (≈ 2× the others), confirming the §8.13 signature. (Note: the §8.13
*transfer-difficulty* ordering — burglary > MV theft > prop-destruction — is a
different metric; by **bias slope** MV theft dominates the cluster, stably.)
burglary vs property-destruction swap places within noise below MV theft.

## D6 — Headline finding

**The §5 and §6 substantive conclusions are ROBUST across the 10K → 5K → 2.5K
threshold range.** Specifically, invariant across all three thresholds:

- the **2/5 significant-axis** structure, with `pct_hispanic` and `adi_natrank`
  significantly negative (over-prediction in high-Hispanic / high-deprivation
  cells) and the other three non-significant;
- the **majority-non-trivial transfer** finding (L2+ between 55.6 % and 67.7 %);
- the **NYC/SAN-hardest** target ranking;
- the **MV-theft-dominant** property-crime bias cluster.

Lowering the threshold adds cells (68 → 81 → 93) and slightly attenuates effect
magnitudes (smaller cells are noisier) **without changing any directional or
significance conclusion** — *provided* sub-threshold degenerate cells (the 2 DC
bands at 2.5K) are screened out. That screening requirement is itself the
argument for a floor: **10K is methodologically defensible**, and the conclusions
do not depend on it.

**Paper integration.** §3.3 (threshold justification): cite this as positive
evidence — the 10K choice is conservative, not outcome-driving; results replicate
at 5K and 2.5K. §8 (limitations): note the 2.5K DC degeneracy as a concrete
illustration of why a per-cell event floor is necessary, and that all headline
estimates are if anything *slightly stronger* at the 10K threshold (less dilution).

## Outputs

Per threshold under `outputs/experiment_r2_{5k,2_5k}/`:
- `metrics.parquet` (per-(city, band) calibration + PLL, bootstrap CIs)
- `fairness_audit_overall.parquet` + `_cohort_band.parquet` + `_per_cell.parquet`
- `transfer_matrix_with_cis.parquet` + `transfer_matrix_raw.parquet`
- `transfer_difficulty.parquet`
- 2.5K only: `fairness_audit_overall_clean.parquet` + `_cohort_band_clean.parquet`
  (degenerate DC cells excluded — the audit numbers used above)
- `v15f_runs/` (12 cities × 5 seeds, 20-feature models)

## Stop-condition check

2 cells outside [0.3, 3.0] at 2.5K (DC aggravated_assault, DC burglary) — flagged
above per stop-condition #3, not halted. 0 such cells at 5K. Memory peak under
50 GB throughout. No training failures across either campaign.
