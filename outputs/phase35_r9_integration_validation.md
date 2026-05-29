# Phase 3.5 — r9-Cell Integration: validation report

**Status:** COMPLETE — closes Phase 3.
**Date:** 2026-05-19
**Window:** [2023-05-01, 2026-05-01) UTC = 36 months.
**Cohort:** 12 cities (BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET, NYC, DAL, SAN).

---

## Inputs (vintages locked)

| Phase | Product | Path |
|---|---|---|
| 3.1 | TIGER 2023 block-group boundaries | `data/us/boundaries/block_groups.parquet` (108,534 BGs, 16,055 cohort) |
| 3.2 | Kontur Population r9 (release 2023-11-01) | `data/us/covariates/kontur_population_r9.parquet` (119,784 cells) |
| 3.3 | ACS 5-yr 2019-2023 BG demographics | `data/us/covariates/acs_5yr_2019_2023.parquet` (108,534 BGs) |
| 3.4 | UW Neighborhood Atlas ADI v4.0.1 (2023) | `data/us/covariates/adi_2023_bg.parquet` (108,534 BGs) |
| 2.1–2.5 | Per-city events parquets (12 cities) | `data/us/{city}/events.parquet` (raw total 3,969,065 rows) |

---

## Methodology decisions (anchored for paper revision)

### D-1: r9-cell coverage = geometry-driven, NOT event-driven

The cohort r9 cell set is the union of all r9 cells whose **centroid lies
within any cohort city's BG collection** (the `city_id` assignment from
`block_groups.parquet`). Zero-event cells are first-class citizens.

Result: **47,369 r9 cells** in the cohort. The prompt's `~119,784`
expected count corresponded to Phase 3.2's bbox-clipped Kontur cell set,
which includes the ~1 km bbox padding ring (water, neighboring
municipalities). The geometry-driven cohort definition correctly
excludes those.

Per-city cell counts **match Phase 3.2 D4 reference exactly** (0.000%
delta on all 12 cities).

### D-2: r9-to-BG attribution = centroid-in-BG with area-weighted fallback

- **Default (centroid attribution):** 46,372 cells (97.9%). r9 cell
  attributed to BG containing its centroid; ACS + ADI covariates
  copied directly from that parent BG.
- **Area-weighted attribution:** 997 cells (2.1%). For r9 cells whose
  parent BG is in the Phase 3.1 boundary-straddle list (34 BGs with
  centroid in city X but <60% area inside X's PLACE polygon), the r9
  hexagon is intersected with all overlapping BGs (any state/city);
  ACS/ADI covariates are area-intersection-weighted means.
  Canonical `parent_geoid` = BG with maximum intersection area.

Attribution distribution by city:

| city | total r9 cells | centroid | area-weighted | aw % |
|---|---:|---:|---:|---:|
| BOS | 1,276 | 1,276 |   0 | 0.00% |
| SEA | 2,920 | 2,719 | 201 | 6.88% |
| MIN | 1,366 | 1,366 |   0 | 0.00% |
| DEN | 3,045 | 3,019 |  26 | 0.85% |
| CHI | 5,707 | 5,518 | 189 | 3.31% |
| DC  | 1,716 | 1,716 |   0 | 0.00% |
| SFO | 1,406 | 1,406 |   0 | 0.00% |
| PHI | 3,529 | 3,529 |   0 | 0.00% |
| DET | 3,374 | 3,374 |   0 | 0.00% |
| NYC | 8,491 | 8,491 |   0 | 0.00% |
| DAL | 8,052 | 7,902 | 150 | 1.86% |
| SAN | 6,487 | 6,056 | 431 | 6.64% |
| **Total** | **47,369** | **46,372** | **997** | **2.10%** |

### D-3: Kontur population is per-r9 already

Kontur's per-r9 population (from Phase 3.2's r8→r9 even-split,
integer-preserving) is used directly; no re-aggregation from BG, no
re-disaggregation from r8. Per-cell `population` field is the Kontur
value (bit-exact).

Cohort population total: **19,311,749** = sum across the 47,369 cohort
cells. **Matches Phase 3.2 D4 cohort-area totals exactly** on all 12
cities (0.000% delta).

### D-4: ADI suppression propagation

- **Centroid attribution** with suppressed parent BG: cell inherits
  parent's flag; `adi_natrank` and `adi_staternk` are null.
- **Area-weighted attribution** with any suppressed contributing BG:
  `adi_suppression_flag = "partial_suppression"`; `adi_natrank` and
  `adi_staternk` = area-weighted mean across the **non-suppressed**
  contributing BGs (suppressed BGs excluded from the denominator). If
  ALL overlapping BGs are suppressed, ranks remain null with
  `partial_suppression` flag.

Cohort-wide ADI suppression distribution (47,369 cells):

| flag | cells | % |
|---|---:|---:|
| (null — no suppression) | 40,145 | 84.75% |
| `PH` | 4,846 | 10.23% |
| `GQ` | 1,208 |  2.55% |
| `GQ-PH` |   783 |  1.65% |
| `partial_suppression` | 346 | 0.73% |
| `QDI` |    41 | 0.09% |

### D-5: event aggregation = monthly per (r9, type_unified), sparse

Stack 12 cities' `events.parquet` → filter to canonical 36-month window
`[2023-05-01, 2026-05-01)` UTC → filter to cohort r9 cells → aggregate
by `(h3_r9, city_id, year_month, type_unified)`. Sparse format (only
emit rows with `event_count > 0`).

---

## D3 — Cross-check sums

### Cross-check #1: events_monthly total vs raw events

| stage | total | drop |
|---|---:|---:|
| Raw events (12-city sum) | 3,969,065 | — |
| Within 36-mo window | 3,895,284 | 1.86% (MIN/DEN/DC had wider date spans) |
| Within cohort r9 cells | 3,864,768 | 0.78% from window (boundary-edge events) |
| **events_monthly.parquet `sum(event_count)`** | **3,864,768** | matches |

Cumulative drop from raw: **2.63%**, under the 5% stop-condition.

Per-city window-drop rates 1.78–2.46%; per-city cohort-cell drop rates
0.03–2.66%, reflecting cities with looser-than-municipal ingest scope
(DEN 2.66%, CHI 1.90%) vs cities ingested tightly to city geometry (NYC
0.03%, SFO 0.05%, PHI 0.27%).

### Cross-check #2: per-city r9 cell count vs Phase 3.2 reference

**12/12 cities = 0.000% delta** — coverage definition is reproducible
across phases.

### Cross-check #3: per-city Kontur population vs Phase 3.2 reference

**12/12 cities = 0.000% delta** — per-r9 Kontur passthrough is bit-exact.

---

## D4 — Per-city integrated summary

| city | r9 cells | population | events (36mo) | area-wt | ADI-suppr % | ADI-natrank null |
|---|---:|---:|---:|---:|---:|---:|
| BOS | 1,276 |   604,721 |    89,908 |   0 | **27.59%** |   352 |
| SEA | 2,920 |   649,849 |   164,148 | 201 |   7.19% |   114 |
| MIN | 1,366 |   382,788 |    72,270 |   0 |   6.59% |    90 |
| DEN | 3,045 |   622,644 |   176,339 |  26 |  19.87% |   605 |
| CHI | 5,707 | 2,647,150 |   665,146 | 189 |   5.98% |   315 |
| DC  | 1,716 |   615,323 |    81,905 |   0 |  15.56% |   267 |
| SFO | 1,406 |   812,626 |   186,993 |   0 |  17.07% |   240 |
| PHI | 3,529 | 1,481,277 |   383,807 |   0 | **23.58%** |   832 |
| DET | 3,374 |   612,355 |   209,415 |   0 |   9.25% |   312 |
| NYC | 8,491 | 8,185,809 | 1,426,039 |   0 | **32.75%** | 2,781 |
| DAL | 8,052 | 1,291,486 |   256,529 | 150 |   4.64% |   373 |
| SAN | 6,487 | 1,405,721 |   152,269 | 431 |  12.64% |   755 |
| **Total** | **47,369** | **19,311,749** | **3,864,768** | **997** | **15.25%** | **7,036** |

---

## Stop-condition audit

| # | Condition | Status |
|---|---|---|
| 1 | Event aggregation total diverges from raw by >5% | **PASS** — 2.63% drop |
| 2 | Per-city r9 cell count deviates from Phase 3.2 by >5% | **PASS** — 0.000% delta on all 12 |
| 3 | Per-city >20% r9 cells with null ADI (propagated + partial) | **3 cities flagged → re-classified** (below) |
| 4 | Per-city >5% r9 cells with no parent BG | **PASS** — by construction, such cells are dropped |
| 5 | `features.parquet` >500 MB OR `events_monthly.parquet` >2 GB | **PASS** — 1.51 MB + 3.11 MB |

### Stop-condition #3 disposition (resolved 2026-05-19)

Three cities exceed the 20% ADI-null-cell threshold:

| city | r9 cells | ADI-suppressed | % |
|---|---:|---:|---:|
| BOS | 1,276 |   352 | 27.59% |
| PHI | 3,529 |   832 | 23.58% |
| NYC | 8,491 | 2,781 | 32.75% |

**Operator decision: re-classify as informative pattern, not a data
defect.** Same root cause as Phase 3.4 §8.11 (Covariate-coverage
heterogeneity across an urban cohort), now amplified at r9 resolution:

- Phase 3.4 BG-level ADI suppression rates were BOS 7.77%, PHI 7.03%,
  NYC 8.20%. The cell-level rates are ~3–4× higher because suppressed
  BGs in dense urban cores are **large institutional parcels** (university
  campuses, hospital complexes, large public-housing developments,
  parkland-adjacent BGs) that own disproportionately many r9 cells
  compared to the small residential BGs that dominate the BG count.
- Concrete examples:
  - **BOS** → Harvard / MIT / BU / Northeastern campus BGs + medical
    center cluster
  - **PHI** → Penn / Drexel / Temple + University City medical complex
  - **NYC** → Columbia, NYU, Mount Sinai + Central Park-bordering
    parcels + Bronx/Brooklyn hospital clusters + Rikers Island
- This pattern is **informative** for downstream modeling: r9 cells
  inside institutional BGs have legitimately different population
  dynamics (transient student/patient populations, non-residential
  daytime population, security-controlled access) that may correlate
  with different crime patterns. Phase 6 fairness audit + Phase 7
  modeling should either (a) stratify by `adi_suppression_flag`,
  (b) impute via nearest non-institutional BG, or (c) treat
  suppression as a binary covariate.
- The 3 flagged cities all have major Tier-1 research/medical
  institutions; the 9 non-flagged cohort cities have smaller
  institutional footprints. Predictable, not pathological.

**Decision logged**: 2026-05-19, operator override after review.
Phase 3.5 closes COMPLETE.

---

## File manifest

| Path | Size | SHA-256 | Description |
|---|---:|---|---|
| **`data/us/r9_cells/features.parquet`** | **1.51 MB** | `040d4e4364d7ff80c7a583fa3cda825ea57a45e951afcb32b6273d3944936f97` | **47,369 cohort r9 cells × 19 cols** |
| **`data/us/r9_cells/events_monthly.parquet`** | **3.11 MB** | `582b9a7574c1aeb02d2e106440998877a273c4cd390bc8138093248b94d5870a` | **1,882,711 sparse rows** |
| `outputs/phase35_r9_integration_validation.md` | — | — | this report |
| `outputs/phase35_r9_integration_summary.json` | <16 KB | — | machine-readable cross-check + per-city summary |
| `scripts/build_phase35_r9_features.py` | — | — | D1 driver (covariate join + attribution) |
| `scripts/build_phase35_events_monthly.py` | — | — | D2 driver (events aggregation) |
| `scripts/build_phase35_validate.py` | — | — | D3 + D4 cross-check + summary |

### features.parquet schema

| Column | Type | Notes |
|---|---|---|
| `h3_r9` | string (15) | r9 cell ID — primary key |
| `h3_r8` | string (15) | parent r8 cell ID |
| `city_id` | string | one of 12 cohort city codes |
| `parent_geoid` | string (12) | BG GEOID; for area-weighted cells, BG with max intersection |
| `population` | int64 | Kontur per-r9 population (passthrough from Phase 3.2) |
| `total_pop_bg` | Int64 | ACS B03002_001E total pop of parent BG |
| `pct_nh_white`, `pct_nh_black`, `pct_nh_asian`, `pct_hispanic`, `pct_minority` | float | ACS race shares |
| `median_hh_income`, `median_home_value` | float | ACS monetary medians |
| `pct_below_poverty`, `pct_bachelors_plus` | float | ACS deprivation/education shares |
| `adi_natrank` | float | ADI national percentile (1–100); null on suppression |
| `adi_staternk` | float | ADI state decile (1–10); null on suppression |
| `adi_suppression_flag` | string | null \| GQ \| PH \| GQ-PH \| QDI \| `partial_suppression` |
| `attribution_method` | string | `centroid` \| `area_weighted` |

### events_monthly.parquet schema

| Column | Type | Notes |
|---|---|---|
| `h3_r9` | string (15) | joins to `features.parquet` |
| `city_id` | string | one of 12 cohort city codes |
| `year_month` | string | `YYYY-MM` |
| `type_unified` | string | one of 11 unified-taxonomy categories |
| `event_count` | int32 | always > 0 (sparse) |

---

## Carry-forward for Phase 4+ and Phase 6+

- **Phase 4 (modeling).** The (features, events_monthly) pair is the
  modeling input. Join key is `h3_r9`. The 47,369 × 36-month panel has
  ~1.7M (cell, month) tuples but only ~1.88M (cell, month, type)
  non-zero rows because most cells have zero events most months for
  most categories — this is the canonical sparse panel.
- **Phase 6 (fairness calibration).** ADI suppression at cell level is
  **structurally non-random**: institutional BGs (universities,
  hospitals, large public housing) are disproportionately represented.
  Cohort-wide rate 15.25%; range [4.64% (DAL), 32.75% (NYC)]. The
  fairness audit will need an imputation or stratification policy for
  these cells; that decision is Phase 6's, not Phase 3.5's.
- **Phase 7 (modeling pipeline).** features parquet exposes both
  cell-level Kontur population AND parent-BG total population for
  density vs deprivation modeling. ACS and ADI passthrough preserves
  unit-of-measurement (BG-level percentages, not r9-cell percentages —
  area-weighted cells carry an explicit `attribution_method` tag so
  downstream code can audit the provenance).

---

## Methodology candidates surfaced in Phase 3.5

No new §8.X subsections. The cell-level ADI-suppression amplification
pattern reinforces Phase 3.4 §8.11 (Covariate-coverage heterogeneity
across an urban cohort); the BG-level → cell-level amplification factor
(~3–4× in dense urban cores with large institutional BGs) is a single-
paragraph addition to §8.11 in the data-section appendix.

---

## Outstanding operator decisions

**NONE** for Phase 3.5; ADI-null-rate disposition resolved inline.
Phase 3 (3.1 + 3.2 + 3.3 + 3.4 + 3.5) **CLOSED 2026-05-19**.
