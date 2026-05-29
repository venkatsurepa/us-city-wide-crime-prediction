# Phase 3.3 — ACS 5-yr 2019-2023 block-group demographics: validation report

**Status:** COMPLETE
**Date:** 2026-05-18
**Scope:** 11 state/district FIPS covering 12 cohort cities (CA covers SFO + SAN).

---

## D1 — Source

| Field | Value |
|---|---|
| Provider | U.S. Census Bureau, American Community Survey |
| API endpoint | `https://api.census.gov/data/2023/acs/acs5` |
| Vintage | **ACS 5-year 2019-2023** (released December 2024) |
| Geography | Block group (12-digit GEOID = state(2) + county(3) + tract(6) + bg(1)) |
| Auth | Census API key required (env `CENSUS_API_KEY` via `dirichlet-experiments/.env`, gitignored, chmod 600) |

### Vintage-alignment note
ACS 5-yr 2019-2023 is the **vintage-aligned companion to TIGER 2023** used
in Phase 3.1, ensuring GEOID join cleanliness against
`data/us/boundaries/block_groups.parquet`. ACS 5-yr 2020-2024 (Dec 2025)
is more current but pairs with TIGER 2024 boundaries; using TIGER 2024
boundaries would force a re-run of Phase 3.1. Vintage pair (TIGER 2023 +
ACS 2019-2023) is consistent with industry-standard practice.

### Variables fetched (14 raw + NAME)

| ACS Table | Description | Raw fields |
|---|---|---|
| B03002 | Hispanic or Latino Origin by Race | _001E (total), _003E (NH White), _004E (NH Black), _006E (NH Asian), _012E (Hispanic any race) |
| B19013 | Median Household Income | _001E |
| **C17002** | Ratio of Income to Poverty Level | _001E (universe), _002E (<0.50), _003E (0.50-0.99) |
| B15003 | Educational Attainment 25+ | _001E (universe), _022E + _023E + _024E + _025E (Bachelor's+) |
| B25077 | Median Owner-Occupied Home Value | _001E |

**Methodology note (poverty table swap):** The Phase 3.3 prompt
specified B17001, but B17001 ("POVERTY STATUS IN THE PAST 12 MONTHS BY
SEX BY AGE") is **suppressed at block-group geography** in ACS 5-yr
2019-2023; the API accepts the variable name but returns `null` for
every BG in every state we tested. C17002 ("RATIO OF INCOME TO POVERTY
LEVEL IN THE PAST 12 MONTHS") is the standard substitute and IS
published at block-group geography. Below-poverty = `C17002_002E +
C17002_003E` (under-0.50 ratio + 0.50-to-0.99 ratio buckets). Verified
on DC: cohort-wide population-weighted poverty = 15.31% (matches
published DC profile). Recorded as a single-paragraph methodology note
in the data-section appendix.

---

## D2 — Per-state fetch

One API call per state (14 vars + NAME, well under the 50-var-per-call
limit), no chunking needed. Total wall-clock 73.5 s for all 11 calls.

| state FIPS | state name | cohort city | TIGER 2023 BG | ACS BG | delta | % delta |
|---|---|---|---:|---:|---:|---:|
| 25 | Massachusetts | BOS | 5,116 | 5,116 | 0 | 0.000% |
| 53 | Washington | SEA | 5,311 | 5,311 | 0 | 0.000% |
| 27 | Minnesota | MIN | 4,706 | 4,706 | 0 | 0.000% |
| 08 | Colorado | DEN | 4,058 | 4,058 | 0 | 0.000% |
| 17 | Illinois | CHI | 9,898 | 9,898 | 0 | 0.000% |
| 11 | District of Columbia | DC | 571 | 571 | 0 | 0.000% |
| 06 | California | SFO + SAN | 25,607 | 25,607 | 0 | 0.000% |
| 42 | Pennsylvania | PHI | 10,173 | 10,173 | 0 | 0.000% |
| 26 | Michigan | DET | 8,386 | 8,386 | 0 | 0.000% |
| 36 | New York | NYC | 16,070 | 16,030 | 40 | 0.249% |
| 48 | Texas | DAL | 18,638 | 18,638 | 0 | 0.000% |
| **Total** | — | — | **108,534** | **108,494** | **40** | **0.037%** |

**Per-state delta audit:** 10 of 11 states match TIGER 2023 BG count
exactly. The 40-BG NY delta is entirely in **Suffolk County (36103,
Long Island)** — all 40 unmatched BGs are outside the NYC cohort
(`city_id` is NULL for every one). These are likely TIGER 2023
boundary-adjustment additions that don't yet have ACS 5-yr 2019-2023
estimates published. No cohort impact.

Stop-condition #3 (per-state delta >5%): well clear — max state delta
is 0.249%.

---

## D3 — Derived shares + null/jam-code handling

Computed per-BG (`out_pct = round(numerator / denominator * 100, 2)`):
- `pct_nh_white = B03002_003E / B03002_001E * 100`
- `pct_nh_black = B03002_004E / B03002_001E * 100`
- `pct_nh_asian = B03002_006E / B03002_001E * 100`
- `pct_hispanic = B03002_012E / B03002_001E * 100`
- `pct_minority = 100 - pct_nh_white`
- `pct_below_poverty = (C17002_002E + C17002_003E) / C17002_001E * 100`
- `pct_bachelors_plus = (B15003_022E + _023E + _024E + _025E) / B15003_001E * 100`
- `median_hh_income` passthrough from B19013_001E
- `median_home_value` passthrough from B25077_001E

**Null / jam-code handling:**
- ACS jam codes treated as NaN: `{-666666666, -222222222, -333333333,
  -555555555, -888888888, -999999999}`. Empty strings + `"null"` also
  → NaN.
- Division-by-zero policy:
  - If `B03002_001E == 0` (BG has zero population): all `pct_*` race
    shares → `0.0`; `population_zero` flag = True.
  - If `C17002_001E == 0` (poverty universe missing): `pct_below_poverty
    → NaN`.
  - If `B15003_001E == 0` (no 25+ adults sampled): `pct_bachelors_plus
    → NaN`.

**Variable-level null counts (cohort-wide, 108,494 rows):**

| variable | null count | % |
|---|---:|---:|
| `total_pop` | 0 | 0.00% |
| `median_hh_income` | 8,530 | 7.86% |
| `pct_below_poverty` | 1,499 | 1.38% |
| `pct_bachelors_plus` | 1,270 | 1.17% |
| `median_home_value` | 12,031 | 11.09% |

Per-cohort-city null check on `total_pop`: **0 nulls in every cohort
city** (well under the 20% stop-condition).

---

## D4 — Join to block_groups.parquet

Left-join on `geoid` (12-char string). Result: 108,534 BG rows preserved;
40 BGs without ACS data (all in NY Suffolk County, non-cohort). Output:

```
data/us/covariates/acs_5yr_2019_2023.parquet (3.01 MB, 108,534 rows)
```

| Column | Type | Notes |
|---|---|---|
| `geoid` | string (12) | join key |
| `city_id` | string |  one of 12 cohort city codes, or null |
| `total_pop` | Int64 | from B03002_001E |
| `pct_nh_white`, `pct_nh_black`, `pct_nh_asian`, `pct_hispanic`, `pct_minority` | float | rounded to 2 decimals |
| `median_hh_income` | float (Int64 in nullable repr) | B19013_001E, or NaN |
| `pct_below_poverty` | float | from C17002, or NaN if universe=0 |
| `pct_bachelors_plus` | float | B15003_(022+023+024+025) / B15003_001 |
| `median_home_value` | float | B25077_001E, or NaN |
| `population_zero` | bool | True if total_pop == 0 |
| `vintage` | string = `"acs5_2019_2023"` | constant per row, NaN on 40 unmatched |

SHA-256: `9960b31dc8ad36f15c9a7ddd2c53bd541a4aa36e49cf69e649f88e4e0863b8a6`

---

## D5 — Per-cohort-city demographic summary

Population-weighted means (race / poverty / education) and population-
weighted medians (income, home value) per cohort city. Weights =
`total_pop` (B03002_001E).

| city | BGs | total pop | NH White | NH Black | NH Asian | Hispanic | poverty | bach.+ | med inc | med home val |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| BOS |   579 |     663,972 | 44.48 | 20.26 |  9.92 | 18.94 | 17.86 | 52.98 | $102,263 |   $687,500 |
| SEA |   538 |     742,844 | 59.88 |  6.50 | 17.04 |  8.19 | 10.28 | 66.95 | $132,316 |   $880,700 |
| MIN |   395 |     426,845 | 59.55 | 18.06 |  5.16 | 10.48 | 17.33 | 52.81 |  $84,821 |   $334,000 |
| DEN |   572 |     714,085 | 54.79 |  8.44 |  3.53 | 27.74 | 11.29 | 53.86 |  $99,333 |   $574,400 |
| CHI | 2,142 |   2,674,173 | 31.87 | 28.04 |  6.93 | 29.98 | 16.89 | 41.03 |  $78,286 |   $313,000 |
| DC  |   571 |     672,079 | 36.57 | 42.54 |  4.01 | 11.57 | 15.31 | 61.33 | $120,203 |   $711,200 |
| SFO |   681 |     836,321 | 37.49 |  4.81 | 34.69 | 15.93 | 10.74 | 59.69 | $152,303 | $1,408,500 |
| PHI | 1,338 |   1,582,432 | 33.58 | 38.85 |  7.71 | 15.20 | 22.17 | 33.13 |  $63,995 |   $229,100 |
| DET |   622 |     636,536 | 10.30 | 76.43 |  1.60 |  7.98 | 31.54 | 16.85 |  $40,240 |    $72,000 |
| NYC | 6,806 |   8,516,202 | 31.30 | 20.83 | 14.52 | 28.42 | 17.40 | 39.54 |  $84,169 |   $793,700 |
| DAL |   870 |   1,336,052 | 28.82 | 23.36 |  3.76 | 41.22 | 17.00 | 34.27 |  $65,379 |   $267,700 |
| SAN |   941 |   1,383,693 | 41.33 |  5.46 | 17.16 | 29.66 | 11.22 | 48.71 | $107,452 |   $811,100 |

(All percentages are pop-weighted means; income + home value are
pop-weighted medians; rounded to 2 decimals for pcts and to whole
dollars for monetary fields.)

### ACS-vs-Kontur cross-check (cohort area)

For each cohort city, compare `total_pop` (ACS B03002_001E, summed
across the city's BGs) against the Phase 3.2 Kontur r9 cohort-area
total (centroid-sjoin into BGs).

| city | ACS total | Kontur (Phase 3.2) | ACS/Kontur ratio |
|---|---:|---:|---:|
| BOS |   663,972 |   604,721 | 1.098 |
| SEA |   742,844 |   649,849 | 1.143 |
| MIN |   426,845 |   382,788 | 1.115 |
| DEN |   714,085 |   622,644 | 1.147 |
| CHI | 2,674,173 | 2,647,150 | 1.010 |
| DC  |   672,079 |   615,323 | 1.092 |
| SFO |   836,321 |   812,626 | 1.029 |
| PHI | 1,582,432 | 1,481,277 | 1.068 |
| DET |   636,536 |   612,355 | 1.039 |
| NYC | 8,516,202 | 8,185,809 | 1.040 |
| DAL | 1,336,052 | 1,291,486 | 1.035 |
| SAN | 1,383,693 | 1,405,721 | 0.984 |

Cohort ACS/Kontur ratio range [0.984, 1.147]; mean ≈ 1.067; all 12
cities in [0.75, 1.25] (Phase 3.3 stop-condition #5 band). ACS runs
~7% higher than Kontur on the smaller cities, consistent with the
Phase 3.2 observation that Kontur's 2023-11 build (from GHSL/Meta
inputs predating ACS) systematically undercounts vs the 2023 ACS
release. Pattern is internally consistent: both Phase 3.2 (Kontur vs
Census mean ratio ~0.95) and Phase 3.3 (ACS vs Kontur mean ratio
~1.07) tell the same story from opposite sides.

---

## Stop-condition audit

| # | Condition | Status |
|---|---|---|
| 1 | Census API returns 4xx/5xx beyond transient retries | **OK** — all 11 state calls returned 200 on first attempt; total wall-clock 73.5 s |
| 2 | API rate limit triggered → register API key | **RESOLVED** — Census API now requires a key for all queries (policy change post-prompt); operator-supplied `CENSUS_API_KEY` saved to gitignored `dirichlet-experiments/.env` (chmod 600) |
| 3 | Per-state BG count delta from TIGER >5% | **OK** — max delta is NY 0.249% (40 BGs in non-cohort Suffolk County) |
| 4 | Any cohort city >20% nulls on `total_pop` | **OK** — 0% nulls on `total_pop` in every cohort city |
| 5 | Per-city ACS/Kontur ratio outside ±25% | **OK** — cohort range [0.984, 1.147]; all in [0.75, 1.25] |

---

## File manifest

| Path | Size | Description |
|---|---:|---|
| `data/us/covariates/raw/acs_5yr_2019_2023/acs_5yr_2023_state{FIPS}.parquet` | 11 files, ~150 KB each | per-state raw cache (re-runnable) |
| **`data/us/covariates/acs_5yr_2019_2023.parquet`** | **3.01 MB** | **108,534 BG-keyed demographic covariates** |
| `outputs/phase33_acs_validation.md` | — | this report |
| `outputs/phase33_acs_per_city_summary.json` | <8 KB | raw per-state + per-city stats |
| `scripts/build_phase33_acs.py` | — | D2+D3+D4 fetch + derive + join driver |
| `scripts/build_phase33_summary.py` | — | D5 per-state and per-city summary driver |
| `<RHYO_PARENT>/.env` | 0.2 KB | gitignored, chmod 600, holds `CENSUS_API_KEY` |

---

## Carry-forward to Phase 3.4 (ADI) and Phase 3.5 (r9 joins)

- **Phase 3.4 (ADI).** UW Neighborhood Atlas state files; no Phase 3.3
  dependency. Will join on `geoid` (12-char) once downloaded.
- **Phase 3.5 (r9 cell construction).** Per-r9-cell attribution will
  area-weight ACS variables (this Phase 3.3 product) by `BG ∩ r9_hex`
  overlay area. The 40 unmatched-to-ACS BGs (NY Suffolk County) are
  outside the NYC cohort and will be skipped at Phase 3.5 BG selection.
- **Phase 6 (fairness calibration).** `pct_minority`,
  `pct_below_poverty`, `pct_bachelors_plus`, `median_hh_income`,
  `median_home_value` are candidate fairness axes per the v2 plan §6.

---

## Methodology candidates surfaced in Phase 3.3

**Single appendix note** — B17001 suppression at BG geography in ACS
5-yr 2019-2023 (substituted with C17002). Not a §8.X subsection
candidate (data-quality note belongs in the data-section appendix).

No other new methodology candidates from Phase 3.3.

---

## Outstanding operator decisions

**NONE.** Phase 3.3 completes cleanly with no operator decision required.
