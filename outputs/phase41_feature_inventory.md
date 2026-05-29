# Phase 4.1 D1 — Feature Inventory

**Source:** `data/us/r9_cells/features.parquet` (Phase 3.5 deliverable)
**Rows:** 47,369  •  **Columns:** 20
**Date:** 2026-05-19

## D1.1 — Per-column summary

| column | dtype | kind | null_n | null_% |
|---|---|---|---:|---:|
| `h3_r9` | str | categorical | 0 | 0.0% |
| `h3_r8` | str | categorical | 0 | 0.0% |
| `city_id` | str | categorical | 0 | 0.0% |
| `parent_geoid` | str | categorical | 0 | 0.0% |
| `population` | int64 | numeric | 0 | 0.0% |
| `total_pop_bg` | Int64 | numeric | 0 | 0.0% |
| `pct_nh_white` | float64 | numeric | 0 | 0.0% |
| `pct_nh_black` | float64 | numeric | 0 | 0.0% |
| `pct_nh_asian` | float64 | numeric | 0 | 0.0% |
| `pct_hispanic` | float64 | numeric | 0 | 0.0% |
| `pct_minority` | float64 | numeric | 0 | 0.0% |
| `median_hh_income` | float64 | numeric | 8,638 | 18.236% |
| `pct_below_poverty` | float64 | numeric | 4,861 | 10.262% |
| `pct_bachelors_plus` | float64 | numeric | 4,564 | 9.635% |
| `median_home_value` | float64 | numeric | 11,841 | 24.997% |
| `adi_natrank` | float64 | numeric | 7,036 | 14.854% |
| `adi_staternk` | float64 | numeric | 7,036 | 14.854% |
| `adi_suppression_flag` | str | categorical | 40,145 | 84.75% |
| `attribution_method` | str | categorical | 0 | 0.0% |

## D1.2 — Numeric column statistics

| column | non_null | min | p25 | p50 | p75 | max | mean | std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `population` | 47,369 | 0.0000 | 62.00 | 234.00 | 484.00 | 4,908 | 407.69 | 584.72 |
| `total_pop_bg` | 47,369 | 0.0000 | 807.00 | 1,307 | 1,823 | 9,183 | 1,386 | 951.52 |
| `pct_nh_white` | 47,369 | 0.0000 | 3.54 | 29.48 | 61.55 | 100.00 | 34.40 | 30.56 |
| `pct_nh_black` | 47,369 | 0.0000 | 0.0000 | 5.76 | 31.28 | 100.00 | 21.93 | 30.67 |
| `pct_nh_asian` | 47,369 | 0.0000 | 0.0000 | 2.41 | 10.63 | 100.00 | 8.40 | 13.70 |
| `pct_hispanic` | 47,369 | 0.0000 | 2.35 | 11.71 | 30.93 | 100.00 | 21.11 | 24.61 |
| `pct_minority` | 47,369 | 0.0000 | 26.77 | 57.49 | 89.80 | 100.00 | 55.85 | 33.84 |
| `median_hh_income` | 38,731 | 2,499 | 58,786 | 89,892 | 135,083 | 250,001 | 102,532 | 58,726 |
| `pct_below_poverty` | 42,508 | 0.0000 | 3.88 | 10.18 | 21.96 | 100.00 | 15.53 | 15.89 |
| `pct_bachelors_plus` | 42,805 | 0.0000 | 17.88 | 39.14 | 65.97 | 100.00 | 42.54 | 27.42 |
| `median_home_value` | 35,528 | 9,999 | 249,200 | 544,400 | 864,900 | 2,000,001 | 618,616 | 461,438 |
| `adi_natrank` | 40,333 | 1.00 | 8.00 | 24.00 | 60.00 | 100.00 | 35.48 | 31.25 |
| `adi_staternk` | 40,333 | 1.00 | 2.00 | 4.00 | 7.00 | 10.00 | 4.55 | 2.83 |

## D1.3 — Categorical / string columns

### `h3_r9`
- distinct values: 47,369
- top 5:
  - `892ab2d5ba3ffff`: 1
  - `892ab2d5ba7ffff`: 1
  - `892ab2d5babffff`: 1
  - `892ab2d5bafffff`: 1
  - `892ab2d5bb3ffff`: 1

### `h3_r8`
- distinct values: 7,495
- top 5:
  - `882ab2d5bbfffff`: 7
  - `882ab2d5b7fffff`: 7
  - `882ab2d5b5fffff`: 7
  - `882ab2d5b3fffff`: 7
  - `882ab2d5b1fffff`: 7

### `city_id`
- distinct values: 12
- top 5:
  - `NYC`: 8,491
  - `DAL`: 8,052
  - `SAN`: 6,487
  - `CHI`: 5,707
  - `PHI`: 3,529

### `parent_geoid`
- distinct values: 12,506
- top 5:
  - `080319800011`: 448
  - `060730094001`: 314
  - `060730100152`: 237
  - `481130171023`: 234
  - `170318388002`: 200

### `adi_suppression_flag`
- distinct values: 5
- top 5:
  - `PH`: 4,846
  - `GQ`: 1,208
  - `GQ-PH`: 783
  - `partial_suppression`: 346
  - `QDI`: 41

### `attribution_method`
- distinct values: 2
- top 5:
  - `centroid`: 46,372
  - `area_weighted`: 997

## D1.4 — Per-city row counts

| city_id | rows | % of cohort |
|---|---:|---:|
| BOS | 1,276 | 2.69% |
| SEA | 2,920 | 6.16% |
| MIN | 1,366 | 2.88% |
| DEN | 3,045 | 6.43% |
| CHI | 5,707 | 12.05% |
| DC | 1,716 | 3.62% |
| SFO | 1,406 | 2.97% |
| PHI | 3,529 | 7.45% |
| DET | 3,374 | 7.12% |
| NYC | 8,491 | 17.93% |
| DAL | 8,052 | 17.0% |
| SAN | 6,487 | 13.69% |
| **Total** | **47,369** | **100.00%** |

Sanity vs Phase 3.5: total 47,369 cells; 12 cities; range BOS 1,276 → NYC 8,491. **MATCHES.**

## D1.5 — Multi-null (compound suppression) analysis

For each cell, count how many of the following 5 socioeconomic/deprivation covariates are simultaneously null: `['adi_natrank', 'median_hh_income', 'median_home_value', 'pct_below_poverty', 'pct_bachelors_plus']`.

**Cohort-wide multi-null distribution:**

| simultaneous nulls | cells | % |
|---:|---:|---:|
| 0 | 32,636 | 68.90% |
| 1 | 7,626 | 16.10% |
| 2 | 1,432 | 3.02% |
| 3 | 814 | 1.72% |
| 4 | 297 | 0.63% |
| 5 | 4,564 | 9.63% |

**Per-city multi-null patterns:**

| city | cells with ≥1 null | cells with all 5 null | mean null count |
|---|---:|---:|---:|
| BOS | 564 | 60 | 0.981 |
| SEA | 263 | 52 | 0.201 |
| MIN | 226 | 43 | 0.337 |
| DEN | 914 | 560 | 1.063 |
| CHI | 1,453 | 220 | 0.431 |
| DC | 593 | 35 | 0.617 |
| SFO | 534 | 129 | 0.844 |
| PHI | 1,363 | 714 | 1.267 |
| DET | 1,161 | 259 | 0.705 |
| NYC | 4,210 | 2,272 | 1.689 |
| DAL | 2,147 | 187 | 0.386 |
| SAN | 1,305 | 33 | 0.370 |

**Reading:** Cells with all 5 columns simultaneously null typically have a parent BG with both ACS data suppression (low-pop or zero-pop BG) AND ADI suppression (institutional GQ/PH/QDI flag). Mostly applies to dense urban cells in institutional BGs (universities, hospitals, large public housing). Pattern is consistent with Phase 3.4 §8.11 + Phase 3.5 amplification.
