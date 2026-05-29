# Experiment E1 — Per-Band Feature Importance Breakdown

**Date:** 2026-05-21  •  **Mode:** read-only (no re-training; gain importance from existing v15f models)
**Goal:** test §7.2 mechanism-2 hypothesis (property bands rely more on density + SES than violent bands).

---

## Mechanism-2 verdict: **PARTIALLY SUPPORTED**

**Hypothesis (§7.2 mechanism 2):** Property-crime bands rely more
heavily on **Density** and **Fairness-axes+SES** features than
violent-crime bands.

| criterion | Property | Violent (full) | directional? | CIs disjoint? |
|---|---:|---:|:---:|:---:|
| **Density** | 31.08% [27.85, 35.40] | 19.67% [8.02, 28.02] | ✓ yes | ✗ no (overlap) |
| **Fairness+SES** | 9.89% [6.30, 12.21] | 8.24% [3.52, 12.14] | ✓ yes | ✗ no (overlap) |

Both criteria are **directionally consistent** with the hypothesis
(Property > Violent on both density and SES), but **neither has
non-overlapping 95% CIs**. Per the §7.2 test protocol, this is a
**partial anchor**, not a strong anchor.

### Robustness caveat (load-bearing for §7.2)

The Violent cluster includes `sexual_assault`, which trained in **NYC
only** (n_cities = 1) and is an outlier: Density 3.03%, Cross-type
60.16%, Fairness+SES 1.42%. It drags the Violent cluster means in
opposite directions on density (down) and cross-type (up). Excluding it
and using the robust 3-band violent cluster (robbery, aggravated_assault,
simple_assault):

| criterion | Property | Violent (ex-sexual_assault) | directional? |
|---|---:|---:|:---:|
| **Density** | 31.08% | 25.22% [22.97, 29.70] | ✓ yes (gap narrows 11.4 → 5.9 pp) |
| **Fairness+SES** | 9.89% | 10.52% [8.32, 13.41] | ✗ **REVERSES** (Violent higher) |

**The Density criterion is directionally robust** to cluster
definition; **the Fairness+SES criterion is fragile** — it holds only
when the anomalous NYC-only sexual_assault model (SES = 1.42%) is
included to depress the violent-cluster mean. With the robust violent
cluster, Fairness+SES is marginally *higher* for violent crime.

**Net verdict: PARTIALLY SUPPORTED — density support is directionally
robust (but CI-overlapping); SES support is not robust to the
sexual_assault outlier.** §7.2 mechanism 2 should be softened: the
density gradient is the defensible half; the SES claim should be
dropped or heavily caveated.

---

## D1 — Feature → group taxonomy (verified against model metadata)

All **20** v15f features map cleanly to the 6 §4.4 groups; **no
unmapped features** (stop-condition #2 PASS).

| group | member features (count) |
|---|---|
| Temporal | lag_1, lag_3, lag_6, rm_2, rm_4, rm_6, rm_12, quarter, trend_slope_6 (9) |
| Density | log_pop_kontur (1) |
| Cross-type | other_types_sum_1t, other_types_sum_rm_4, type_rank_in_cell (3) |
| Fairness+SES | pct_nh_black, pct_hispanic, pct_nh_asian, adi_natrank, median_hh_income (5) |
| Spatial | nb_sum_1t (1) |
| ADI-suppression-flag | adi_suppressed_int (1) |

---

## D2/D3 — Per-band cohort-pooled importance (%)

Total-gain-weighted across cities where the band trained. 68 (city,
band) cells × 6 groups = 408 per-cell rows; 9 bands × 6 groups = 54
cohort rows. Per-band sums = 100.00% (stop #3 PASS).

| band | cluster | Temporal | Density | Cross-type | Fairness+SES | Spatial | ADI-flag | n_cities |
|---|:--:|---:|---:|---:|---:|---:|---:|---:|
| larceny_theft | P | 60.44 | 28.70 | 4.85 | 4.38 | 1.50 | 0.12 | 12 |
| motor_vehicle_theft | P | 34.21 | **37.64** | 14.63 | 10.89 | 2.47 | 0.17 | 11 |
| property_destruction_vandalism | P | 28.85 | 30.98 | 25.88 | 12.26 | 1.91 | 0.11 | 10 |
| burglary | P | 32.72 | 27.02 | 26.16 | 12.05 | 1.87 | 0.19 | 8 |
| simple_assault | V | 45.88 | 29.70 | 13.92 | 8.32 | 2.03 | 0.15 | 10 |
| aggravated_assault | V | 32.46 | 22.99 | 29.89 | 13.41 | 1.16 | 0.09 | 5 |
| robbery | V | 29.18 | 22.97 | 35.75 | 9.83 | 2.23 | 0.04 | 3 |
| sexual_assault | V | 35.21 | 3.03 | **60.16** | 1.42 | 0.00 | 0.18 | 1 ⚠ |
| drug_weapon_public_order | O | 56.78 | 18.00 | 16.75 | 7.12 | 1.27 | 0.08 | 8 |

⚠ sexual_assault: NYC-only (n=1); anomalous Cross-type 60% / Density 3%.

---

## D4 — Cluster comparison (%)

| cluster | n_bands | Temporal | Density | Cross-type | Fairness+SES | Spatial | ADI-flag |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Property** | 4 | 39.05 | **31.08** | 17.88 | **9.89** | 1.94 | 0.15 |
| **Violent** | 4 | 35.68 | 19.67 | **34.93** | 8.24 | 1.36 | 0.11 |
| Other (drug_weapon) | 1 | 56.78 | 18.00 | 16.75 | 7.12 | 1.27 | 0.08 |

### Within-cluster feature-group ranking (the interpretable signature)

- **Property:** Temporal (39.1) > **Density (31.1)** > Cross-type (17.9) > Fairness+SES (9.9) > Spatial (1.9) > ADI-flag (0.1)
- **Violent:** Temporal (35.7) > **Cross-type (34.9)** > Density (19.7) > Fairness+SES (8.2) > Spatial (1.4) > ADI-flag (0.1)

**The cleanest cluster difference is the #2 feature group:** property
crime's second-most-important signal is **Density** (population
predicts where theft happens), while violent crime's is **Cross-type**
(violence co-occurs with other crime types in the same cell). This
ranking inversion is a more robust mechanism signature than the
hypothesized density/SES magnitude gap, and survives the sexual_assault
exclusion (Violent ex-SA Cross-type 26.5% still ≈ Density 25.2%, both
above Property's Cross-type 17.9%).

**Unhypothesized finding worth surfacing to §7.2:** the Property/Violent
distinction is better characterized as **Density-driven vs
Cross-type-driven** than as the originally-hypothesized "property relies
more on SES." The SES gap is small (9.9 vs 8.2) and not robust; the
Cross-type gap is large (17.9 vs 34.9) and robust.

---

## §4.4 cohort-wide consistency check (stop #4)

E1's total-gain-weighted cohort-pooled importance vs the paper §4.4
reported numbers:

| group | E1 cohort-pooled | §4.4 paper | deviation |
|---|---:|---:|---:|
| Temporal | 49.11% | 48.60% | 0.51 pp |
| Density | 26.94% | 26.90% | 0.04 pp |
| Cross-type | 15.05% | 15.00% | 0.05 pp |
| Fairness+SES | 7.15% | 7.20% | 0.05 pp |
| Spatial | 1.62% | 1.60% | 0.02 pp |
| ADI-suppression-flag | 0.13% | 0.13% | 0.00 pp |

**Max deviation 0.51 pp** (well under the 10% stop-condition). E1's
per-band breakdown sum-weights back to the §4.4 cohort-wide numbers
essentially exactly — the per-band decomposition is internally
consistent with the headline.

---

## Stop-condition audit (all PASS)

| # | Condition | Status |
|---|---|---|
| 1 | Any (city, band, seed) model fails to load | **PASS** — all 340 models loaded |
| 2 | Unmapped features > 5% of gain | **PASS** — 0 unmapped (all 20 features grouped) |
| 3 | Cluster/band importance ≠ ~100% | **PASS** — per-band sums = 100.00% |
| 4 | §4.4 consistency fails by > 10% per group | **PASS** — max deviation 0.51 pp |
| 5 | Runtime > 2 hrs | **PASS** — < 1 min |

---

## File manifest

| Path | Description |
|---|---|
| `scripts/experiment_e1.py` | extraction + pooling + verdict driver |
| `outputs/experiment_e1_per_city_band_importance.parquet` | 408 rows (68 cells × 6 groups) |
| `outputs/experiment_e1_per_band_cohort.parquet` | 54 rows (9 bands × 6 groups) |
| `outputs/experiment_e1_cluster_comparison.parquet` | 18 rows (3 clusters × 6 groups) |
| `outputs/experiment_e1_summary.json` | machine-readable verdict + numbers |
| `outputs/experiment_e1_report.md` | this report |

---

## §7.2 paper-edit recommendation (deferred to chat-side)

1. **Mechanism 2 density half — KEEP, soften:** Property bands rely more
   on Density (31.1% vs 19.7%), directionally robust but CI-overlapping.
   State as a directional tendency, not a sharp result.
2. **Mechanism 2 SES half — DROP or heavily caveat:** the Property >
   Violent SES gap (9.9% vs 8.2%) reverses (10.5% > 9.9%) when the
   NYC-only sexual_assault outlier is removed. Not a defensible anchor.
3. **Reframe as Density-vs-Cross-type:** the robust, interpretable
   cluster difference is that property crime is **density-driven** (#2
   feature group) while violent crime is **cross-type-driven** (#2
   feature group). This is a cleaner §7.2 mechanism than the original
   density/SES framing and survives all robustness checks.
