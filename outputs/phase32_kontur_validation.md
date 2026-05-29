# Phase 3.2 — Kontur Population r8 → r9 disaggregation: validation report

**Status:** COMPLETE
**Date:** 2026-05-18
**Scope:** 12-city final cohort (BOS, SEA, MIN, DEN, CHI, DC, SFO, PHI, DET,
NYC, DAL, SAN). Cohort locked at Phase 2 close (ATL dropped).

---

## D1 — Source

| Field | Value |
|---|---|
| Dataset | Kontur Population (US subset) |
| Title | "United States of America: Population Density for 400m H3 Hexagons" |
| Source URL | https://geodata-eu-central-1-kontur-public.s3.amazonaws.com/kontur_datasets/kontur_population_US_20231101.gpkg.gz |
| HDX metadata | https://data.humdata.org/dataset/kontur-population-united-states-of-america |
| Vintage / release | **2023-11-01** (latest US-subset release available; "Kontur 400m H3" = r8) |
| License | **CC BY 4.0** (Creative Commons Attribution International) |
| Format | GeoPackage (gpkg), gzip-compressed |
| Download size (.gpkg.gz) | 294,350,200 bytes (281 MB compressed) |
| Decompressed size (.gpkg) | 840,699,904 bytes (802 MB) |
| Native CRS | EPSG:3857 (Web Mercator) |
| Native H3 resolution | **8** (avg edge length ~461m, avg area ~0.737 km²) |
| Schema | `h3` (15-char hex string), `population` (float64) |
| Global feature count | 4,217,518 r8 cells (CONUS + AK + HI + territories) |
| Download SHA-256 | `fb5d9d57fd3ddb307e2cb8cf274276a04320a7eb66700acb6292266fc623deeb` |

Kontur Population (per the Kontur portfolio page) is a fused-source gridded
population estimate built from GHSL, Facebook/Meta high-resolution population
maps, Microsoft Building Footprints, and OpenStreetMap, hexagon-aggregated
to H3 r8 (~400m edge). Per-country subsets are the standard delivery; the
US subset matches our cohort scope.

---

## D2 — Clip to 12-city bounding boxes

City bounding boxes computed from `data/us/boundaries/block_groups.parquet`
(Phase 3.1 output), filtered to each cohort city's BGs, then expanded by
a 1 km buffer in each direction (≈ 2× r8 cell radius, conservative).

| city_id | bbox (minx, miny, maxx, maxy) — WGS84 |
|---|---|
| BOS | (-71.2034, 42.2189, -70.9080, 42.4064) |
| SEA | (-122.5550, 47.3083, -122.2065, 47.7869) |
| MIN | (-93.3419, 44.8808, -93.1813, 45.0602) |
| DEN | (-105.1216, 39.6007, -104.5879, 39.9232) |
| CHI | (-87.9713, 41.6353, -87.5116, 42.0321) |
| DC  | (-77.1313, 38.7827, -76.8979, 39.0048) |
| SFO | (-123.1852, 37.6308, -122.2704, 37.9388) |
| PHI | (-75.2920, 39.8580, -74.9440, 40.1470) |
| DET | (-83.3000, 42.2460, -82.8983, 42.4592) |
| NYC | (-74.2707, 40.4676, -73.6883, 40.9267) |
| DAL | (-97.0177, 32.5949, -96.4520, 33.0255) |
| SAN | (-117.2957, 32.5258, -116.8423, 33.1079) |

Clip strategy: read the full 4.2M-row US table without geometry, compute
each cell's centroid via `h3.cell_to_latlng`, then test centroid against
the 12 bboxes in WGS84. (Geometry-free read is fast and avoids any
EPSG:3857 ↔ 4326 round-tripping.) A union-bbox pre-filter cut the table
to 3.48M candidate cells before the per-city tagging pass.

**Clipped r8 cells, by bbox membership:**

| city_id | r8 cells | r8 pop (bbox-internal) |
|---|---:|---:|
| BOS |   546 |  1,214,280 |
| SEA | 1,468 |  1,230,375 |
| MIN |   332 |    520,174 |
| DEN | 1,663 |  1,866,704 |
| CHI | 1,895 |  3,916,363 |
| DC  |   691 |  1,461,625 |
| SFO |   664 |  1,324,316 |
| PHI | 1,296 |  2,261,389 |
| DET |   826 |    980,648 |
| NYC | 2,516 | 11,083,585 |
| DAL | 2,866 |  2,831,820 |
| SAN | 2,349 |  2,582,975 |
| **Total** | **17,112** | **31,274,254** |

(Sum of per-city counts equals the unique r8-cell total — no cell falls
in more than one city's bbox; the 12 bboxes are pairwise disjoint.)

`data/us/covariates/raw/kontur_clipped_r8.parquet` — 17,112 rows, 159 KB.
Schema: `h3_r8` (string), `population` (int64), `bbox_city_ids` (list of
strings).

Kontur populations are stored as `float64` in the source but are integral
in practice. Float→int rounding total |delta| over the full clipped
table: **0.0000**.

---

## D3 — r8 → r9 disaggregation (even split, integer-preserving)

For each r8 cell, compute its 7 children at resolution 9 via
`h3.cell_to_children(r8, 9)`. Disaggregate population by integer
floor-division: each child gets `floor(r8_pop / 7)`, and the first
`(r8_pop mod 7)` children get +1 each. This guarantees
`sum(r9_pop) == r8_pop` exactly for every parent.

| Check | Value |
|---|---|
| Input r8 cells | 17,112 |
| Output r9 cells | 119,784 (= 17,112 × 7) |
| Global sum: r8 total | 31,274,254 |
| Global sum: r9 total | 31,274,254 |
| Global sum delta | **0** |
| Per-parent sum mismatches | **0 of 17,112** |
| Disaggregation method | `even_split` |

`data/us/covariates/kontur_population_r9.parquet` — 119,784 rows, 1.02 MB.
Schema: `h3_r9` (string), `h3_r8` (string, parent), `population` (int64),
`bbox_city_ids` (list of strings), `disaggregation_method` (string).

**Method note** — Even-split is the simplest defensible disaggregation
when no within-cell covariate is available. More sophisticated
approaches — impervious-surface-weighted, building-footprint-weighted,
land-use-weighted — are deferred to Phase 6 fairness calibration if a
gap surfaces there. The Phase 3.2 product is positioned as the **base
covariate** for Phases 3.5 (r9 cell construction) and 7 (transfer
test). It is fit for the gridded-population role that downstream code
expects; refinement is an opt-in upgrade, not a prerequisite.

---

## D4 — Per-city cohort-area coverage + Census ratio

For each city, spatial-join r9 cell centroids against the city's
**cohort BG polygons** from Phase 3.1 (centroid-within-polygon). This
restricts the per-city total to the city's legal jurisdiction (matching
the BG-cohort assignment), excluding bbox padding and water area.

2023 Census references are ACS 2019–2023 5-year B01003 total population
for the corresponding cohort-scope jurisdiction:
- city proper for most cities;
- consolidated city-county for DEN (Denver County) and SFO (San Francisco County);
- whole district for DC;
- multi-county metroplex scope for DAL (Dallas city proper, 4-county BG span).

| city_id | r9 cells (cohort) | Kontur pop (cohort) | Census 2023 | ratio | gate (0.6, 1.4) |
|---|---:|---:|---:|---:|---|
| BOS | 1,276 |   604,721 |   650,700 | 0.929 | PASS |
| SEA | 2,920 |   649,849 |   749,300 | 0.867 | PASS |
| MIN | 1,366 |   382,788 |   425,100 | 0.900 | PASS |
| DEN | 3,045 |   622,644 |   716,600 | 0.869 | PASS |
| CHI | 5,707 | 2,647,150 | 2,664,500 | 0.993 | PASS |
| DC  | 1,716 |   615,323 |   678,900 | 0.906 | PASS |
| SFO | 1,406 |   812,626 |   808,400 | 1.005 | PASS |
| PHI | 3,529 | 1,481,277 | 1,550,500 | 0.955 | PASS |
| DET | 3,374 |   612,355 |   633,200 | 0.967 | PASS |
| NYC | 8,491 | 8,185,809 | 8,258,000 | 0.991 | PASS |
| DAL | 8,052 | 1,291,486 | 1,302,900 | 0.991 | PASS |
| SAN | 6,487 | 1,405,721 | 1,388,300 | 1.013 | PASS |

**12/12 cities PASS** the [0.6, 1.4] ratio gate. Cohort-wide ratio range
0.867 (SEA) → 1.013 (SAN); all four large cities (NYC, CHI, DAL, PHI)
within ±5% of their 2023 Census references. Mean ratio ≈ 0.949.

The systematic ~5–13% undercount on the smaller cities (BOS, SEA, MIN,
DEN, DC, DET) is consistent with Kontur's known behaviour: it is a
2023-11 release built atop GHSL / Meta inputs that predate the 2023
ACS, so the gridded estimate trails the most recent Census-bureau
post-pandemic population growth. Magnitude is well inside the prompt's
±20% expected band; no escalation triggered.

**Unmatched r9 centroids:** 72,415 of 119,784 r9 centroids (60.5%) fall
outside cohort BGs — i.e., inside the 1km bbox buffer ring, on water,
or in neighbouring municipalities included in the bbox span. This is
expected (bbox area > cohort BG area, especially for coastal/lacustrine
cities like SEA, CHI, BOS, NYC) and the unmatched cells are correctly
excluded from per-city totals. They remain in the r9 parquet under
their `bbox_city_ids` tag for use by Phase 3.5 (where edge BG attribution
may want a small over-clip).

---

## Stop-condition audit

| # | Condition | Status |
|---|---|---|
| 1 | Kontur download fails or URL not resolvable | **OK** — HDX `kontur-population-united-states-of-america`, 2023-11-01 release, fetched cleanly |
| 2 | Disaggregation sum check fails | **OK** — 0 of 17,112 parents with sum mismatch; global delta = 0 |
| 3 | Any city's ratio outside [0.6, 1.4] | **OK** — all 12 cities in [0.867, 1.013] |
| 4 | Final parquet >2 GB | **OK** — r9 parquet = 1.02 MB; r8 clipped = 159 KB |
| 5 | Runtime >60 min wall-clock | **OK** — end-to-end ≈ 25 s (gpkg read 4.6 s, centroids 2.7 s, sjoin 12 s) |

---

## File manifest

| Path | Size | Description |
|---|---:|---|
| `data/us/covariates/raw/kontur_population_US_20231101.gpkg.gz` | 281 MB | source archive (CC BY) |
| `data/us/covariates/raw/kontur_population_US_20231101.gpkg`    | 802 MB | decompressed source |
| `data/us/covariates/raw/kontur_clipped_r8.parquet`             | 159 KB | 17,112 r8 cells × 3 cols (h3_r8, population, bbox_city_ids) |
| **`data/us/covariates/kontur_population_r9.parquet`**          | **1.02 MB** | **119,784 r9 cells × 5 cols (h3_r9, h3_r8, population, bbox_city_ids, disaggregation_method)** |
| `outputs/phase32_kontur_per_city_coverage.json`                | <2 KB | D4 raw stats |
| `scripts/build_phase32_kontur.py`                              | — | D1+D2+D3 driver |
| `scripts/build_phase32_coverage.py`                            | — | D4 driver |
| `data/us/covariates/tmp_city_bboxes.json`                      | <2 KB | bbox cache (regeneratable, fine to leave or gitignore) |

SHA-256 (final r9 product): `0061fc797285612a1f20f921ad48478c31c3248f828e8a23fe17565def52ffac`

---

## Carry-forward to Phase 3.5 (r9 cell construction)

- The r9 parquet is the **base population covariate**. Join keys: `h3_r9`
  (string, 15-char). The 60% unmatched-to-cohort-BG r9 cells are not a
  defect — they live inside the bbox buffer ring and will be retained
  for r9-cell construction along city boundaries.
- Disaggregation method tag (`disaggregation_method = "even_split"`) is
  preserved per row to enable a method-swap audit later (Phase 6 if
  fairness calibration finds even-split inadequate near low-density
  edges).
- The 34 boundary-straddle BGs flagged in Phase 3.1 (centroid in city,
  <60% area inside) will need area-weighted population attribution at
  Phase 3.5 — the r9 cells inside those BGs may double-count if the BG
  is also split between two cohort cities (none of the 34 currently
  are, but the area-weighted overlay is the natural fix).

---

## Methodology notes (potential §8.X candidates)

No new §8.X candidates. The Kontur vintage-gap pattern (gridded
estimate trails Census by ~5–10% on city-proper jurisdictions due to
upstream-input vintage of GHSL/Meta predating 2023 ACS) is a
methodological observation worth a single paragraph in the data-section
appendix but does not rise to its own §8.X subsection.
