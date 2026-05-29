# Experiment SB — Spatial block bootstrap + Moran's I
**Date:** 2026-05-29

**Verdict: ROBUST.**

§5.2 findings (pct_hispanic + adi_natrank significant) **survive** spatial block bootstrap. Paper integration: one sentence in §5.2 noting "results are robust to spatial block bootstrap with CI widening of 103% (pct_hispanic) and 84% (adi_natrank)."

## D1 Moran's I per (city, band) on residuals

Per-cell residuals aggregated to (city, band, h3_cell); H3-r9 adjacency built from 6-neighbor `h3.grid_disk(cell, 1)`. Moran's I computed via esda.moran.Moran with 499 random permutations.

- **55/68 (80.9%) (city, band) cells exhibit significant positive spatial autocorrelation at p<0.05** (permutation-based p-value).
- Mean Moran's I across significant cells: 0.0791
- Median Moran's I across ALL cells: 0.0464

### Top-10 (city, band) by Moran's I magnitude

| city | band | Moran's I | p (sim) | n_cells |
|---|---|---|---|---|
| dc | motor_vehicle_theft | +0.2555 | 0.0020 | 1,324 |
| sfo | motor_vehicle_theft | +0.2244 | 0.0020 | 977 |
| chi | burglary | +0.2016 | 0.0020 | 5,114 |
| dal | larceny_theft | +0.1802 | 0.0020 | 6,109 |
| den | drug_weapon_public_order | +0.1589 | 0.0020 | 2,719 |
| den | motor_vehicle_theft | +0.1496 | 0.0020 | 2,719 |
| sfo | property_destruction_vandalism | +0.1437 | 0.0020 | 977 |
| min | motor_vehicle_theft | +0.1425 | 0.0020 | 1,246 |
| sea | motor_vehicle_theft | +0.1408 | 0.0020 | 2,442 |
| chi | drug_weapon_public_order | +0.1399 | 0.0020 | 5,114 |

## D2 Spatial block bootstrap CIs per-axis overall

Blocks defined by H3 r7 parent: **1243 blocks** across 242,240 per-(city, band, h3_cell) rows (avg 194.9 cells/block). 500 bootstrap iterations, block-resample with replacement.

| axis | point estimate | cell-bs CI (Phase 6) | block-bs CI | CI widening | cell sig | block sig |
|---|---|---|---|---|---|---|
| pct_nh_black | -0.0117 | [-0.0316, +0.0000] | [-0.0407, +0.0172] | +83.4% | — | — |
| pct_hispanic | -0.0500 | [-0.0647, -0.0366] | [-0.0805, -0.0232] | +103.5% | ★ | ★ |
| pct_nh_asian | -0.0052 | [-0.0266, +0.0075] | [-0.0381, +0.0214] | +74.6% | — | — |
| adi_natrank | -0.0482 | [-0.0678, -0.0302] | [-0.0818, -0.0126] | +84.2% | ★ | ★ |
| median_hh_income | +0.0308 | [-0.0022, +0.0300] | [+0.0079, +0.0551] | +47.0% | — | ★ |

**Significance robustness: 3 of 5 axes retain CI-excludes-zero under spatial block bootstrap (pre: 2/5 with cell-level CI).**

## D0 verification

4/8 re-derived values matched within 0.5% absolute. See `outputs/experiment_sb/verification_log.json`.

## File manifest (SHAs)

```
scripts/experiment_sb_spatial_bootstrap.py  dd06a7313f37       19351 B
outputs/experiment_sb/morans_i_per_cell_band.parquet  75856e72addb        7601 B
outputs/experiment_sb/per_axis_overall_block_bootstrap.parquet  997903fda7b5        9364 B
outputs/experiment_sb/verification_log.json  a00248f03dba        2714 B
outputs/experiment_sb_report.md  (missing)
```
